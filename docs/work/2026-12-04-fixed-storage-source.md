# Fixed special-storage source admission (#337)

PYR4-D started from `b177503c9be5e41467aafdc8d0696222d8ccadda`. The source slice admits an ordered code-6 or code-16 computation record in RORB_GE 002 with zero graphical storage declarations. The supported definition is discharge flag 1, a count of ordered S–Q pairs, zero drawdown, and elevation–storage flag 0. Volumes are in m³ and discharge is in m³/s. S is nonnegative and nondecreasing. Q begins at zero and strictly increases. The source and typed JSON preserve the ordered pairs, name, control placement and code-16 print intent. Unchanged CATG bytes can be recovered through the existing original-byte API. The edited writer and all engine/package adapters explicitly refuse the unqualified routing slice.

## Evidence and scope

R1 §§2.4.4–2.4.5, Table 5-2 items 2.1–2.23, and the installed South Creek DESIGN `sckdes.cat` witness establish the computational source form and linear interpolation. R1 places the no-drawdown initial state at cease-to-flow level. The South Creek example also contains other controls and does not establish CMD 6.44 routing. The authenticated retained #197 archive has 47 original CATGs. Its seven declared-storage models use flags 2 or 3 in the fixed storage operations, with no matching flag-1 wet report. Their graphical payloads remain outside this admission.

One wet CMD discriminator reused the `review-design-baseline` public registered model and exact STM. It inserted a single storage immediately before the terminal print and relocated only PAR file references. The effective event used 0.5 h timesteps, lumped `kc=10`, `m=0.8`, IL 24 mm and CL 5 mm/h. The Windows executable banner was 6.44 (12 March 2019) and its SHA-256 was `10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`. Each successful code-16 run yielded 201 rows with the native one-based clock from 0.5 to 100.5 h. Model elapsed time is 0 to 100 h. The legend binds `Hyd001` to storage outflow, `Hyd002` to storage inflow and `Hyd003` to the downstream print. Downstream Q equals outflow in all 201 rows. The gentle code-6 variant gives the same 201 outflow ordinates in the ordinary print alone. Native reported peaks, times and inclusive volume tokens are retained separately. No sampled storage state was printed in this no-elevation profile.

The unchanged ordinary `python-cmd` case matches all 201 printed inflow ordinates in each code-16 wet comparison. The independent diagnostic uses the full upstream Q, interpolates the table in `S + Δt Q / 2`, and enforces a single trapezoidal continuity step per output interval. It is a discriminator for the integration rule. It is not an engine output or an acceptance threshold.

| Table pairs (m³, m³/s) | Matching printed outflow / 201 | Max / RMS Q error (m³/s; % of CMD peak) | Signed peak error (m³/s; %) | First peak index offset | Signed physical volume error (m³; %) |
| --- | ---: | --- | --- | ---: | --- |
| `(0,0) (72000,20) (180000,2000)` | 159 | 18.069 / 2.742; 9.498% / 1.442% | +5.810; +3.054% | −1 | +16,468.12; +0.32015% |
| `(0,0) (72000,20) (720000,250)` | 164 | 0.427 / 0.083; 0.232% / 0.045% | +0.301; +0.163% | 0 | +935.92; +0.01814% |
| `(0,0) (72000,20) (900000,250)` | 161 | 0.340 / 0.068; 0.189% / 0.038% | +0.286; +0.159% | 0 | −259.28; −0.00502% |
| `(0,0) (288000,20) (3000000,250)` | 144 | 0.102 / 0.020; 0.075% / 0.015% | +0.058; +0.043% | 0 | +300.69; +0.00583% |

The absolute continuity residual of the independent single-step calculation stays below `3e-10 m³`. At native row 18 in the steep table the candidate gives 92.523 m³/s against 74.454 m³/s, and the native recession crosses back below 20 m³/s between rows 42 and 43. Substituting the previous printed state into a single step cannot remove the difference. Even the collinear variant deviates from a single step. Some of its native rows are consistent with subdivided trapezoids, but the native choice, order and precision remain unresolved. A residual calculated from only the printed native grid cannot establish internal native continuity. For example, steep-case printed trapezoidal inflow minus outflow is 16,484.4 m³, whereas the final printed outflow implies about 21.6 m³ of storage by interpolation. The native reported volumes for this case were `5.16E+06` inflow and `5.14E+06` outflow. An overrun variant ending at `(130000,45)` exits 0 but reports `range of stor-disch or stor-elev table exceeded` at 45 m³/s and emits no complete flow table.

## Local continuation

Retain the wet CMD captures and full comparison arrays in local custody. The steep and gentle code-16 original report hashes are `778bbb6fb5d06d5466330ba976a75a7bb2624e35cb833b31fcd3199a08596d7b` and `22e06a8836d0b28b7d8abbe1681df8d6b4d6de10030b8048517ccd15c17db1ab`. To recreate the discriminator, use the fixture `review-design-baseline` triplet, insert code 16 and the name `Fixed storage probe` ahead of the last code 7, then write `1,0,3`, the listed six table values followed by `-99`, and `0,-99`. Leave the graphical comments and STM unchanged. Relocate the two PAR paths, use verbosity 3, and retain native stdout/stderr, report, log and output file hashes. Use the collinear table at rows 14–17 to discriminate subdivisions without a table-corner ambiguity, then test the resulting rule without tuning against the steep-table crossing and recession. A matched nonempty flag-1 graphical record is still required to widen graphical admission.

[#336](https://github.com/Chain-Frost/pyrorb/issues/336) and [#340](https://github.com/Chain-Frost/pyrorb/issues/340) remain separate. For shared state, R1 distinguishes no drawdown, a negative volume relative to cease-to-flow, and a positive initial elevation in metres using the same datum as the H–S and outlet data. The H–S table/formula and fill-before-routing require an effective-state native comparison before dispatch. PYR4-E owns weir and pipe outlet calculations. PYR4-A owns the [single feature matrix](../CMD_FEATURE_MATRIX.md).

## Software verification

Windows 10, Python 3.14.6, source `e801da115ca001fc94b3e0ae79a987a0031452ab`, Git tree `5a773a2ad7539df378ea1d2743631c1b683e8278`. The archive was built from the same tree before the unpublished commit author was changed to GitHub's privacy-preserving address. The package-code fingerprint is `ff2ad1e085f4e8e4f84333060b4bf3c53810b4dbf06d71f59799df15be93e0bf` and the isolated wheel SHA-256 is `07e87c695b080604dfc1b4cdb84e2cbb94a77f245c2639f86448e2575bd6aa87`.

Repository checks, Ruff and strict Pyright passed. The clean editable source suite passed 2,719 tests with 28 skips for optional Numba, unavailable symlinks or optional RORB data, and POSIX-specific cases. An initial ambient run encountered a legacy installed namespace and a missing import in the spawned MCP process. The isolated wheel passed 143 focused tests. The full-index preflight verified 254 files. All 50 complete individual fresh ordinary source and installed reports agree, including 19,550 printed Q ordinates, 48 reporting-scalar passes and two undefined zero-flow peak times. The wheel ran from outside the source checkout under Python isolated mode with a verified external installed package origin. [Draft PR #362](https://github.com/Chain-Frost/pyrorb/pull/362).

## Prescribed-inflow nonlinear storage and free weir

On PR #362 the reference `python-cmd` engine imports an authored zero-subarea GE 002 CATG with a code-9 prescribed inlet and one terminal-adjacent storage. The DESIGN STM supplies the inlet directly. Both the nonlinear flag-0 formula and a single free weir with a tabulated elevation–storage relation use the shared fixed-storage evaluator. This reuses the existing continuity iteration and adds midpoint-controlled subdivision. The existing linear recurrence, engine default and compiled storage refusal are preserved.

The tests in `tests/test_cmd_prescribed_storage.py` bind the authored input triplets and original printed outflow tokens from two fresh native CMD 6.44 witnesses. CMD returned zero for both. Each witness has 49 ordinates on a half-hour grid with an exact prescribed inlet. The production project runner matches all 98 outflow ordinates at four-decimal native precision. It also matches the peak increment and checks physical trapezoidal volume against the report's rounding bound. The fixture includes the original report digests and omits machine-local paths. No private data or executable is required to repeat the production comparisons.

The bounded profiles require zero drawdown and a dry first inlet sample for nonlinear or weir routing. Generic flag-1 table execution, combined weir and pipe outlets, multiple weirs and broader numerical qualification remain open under #337–#340 and #5. The tests establish the named candidate comparisons. Independent review and hosted checks remain part of the PR.

The checked software revision is `04f8c0d678702e35e928e2b231a051db3d1189d1`, tree `5b2d33191be5b24fff229e48c858dfc0fd726a15`. Windows 10 / Python 3.14.6 passed Ruff, strict Pyright and 58 focused source and isolated-wheel tests. The wheel SHA-256 is `5f83c902203dfef472b22560774fa50e6aa6c74716dec1a54b234d88d57ba5ef` and package-code fingerprint is `f604933260b9ba51538d200cb4a5fa7d6501c0689ddadaab4b5147bad7e21001`. Full-index preflight verified 254 files. The source and installed-wheel probes emitted identical complete results for all 50 ordinary CMD cases with 19,550 printed ordinate matches, 48 scalar passes and two undefined zero-flow peak times.

## Combined outlets and linear drawdown

The reference backend now admits one combined free weir and circular pipe group with a tabulated elevation-storage relation. It forms one release rating with the two inlet-control equations, the outlet-control relation and its rising-head takeover rule, then uses the existing fixed-storage router. Linear flag-0 storage supports a volume deficit without an elevation relation or an initial elevation below cease-to-flow in a signed H-S table. The fill loop consumes each prescribed inlet ordinate against the deficit and passes only the excess discharge in the crossing sample to the live-storage solver. Storage diagnostics retain negative volumes before filling, and table-based elevation uses the supplied datum.

Five new prescribed-inflow CMD 6.44 witnesses use a half-hour interval and 49 rows each. The fixed integer inflow matches the original printed inlet at both the upstream and storage sites. Product source and wheel tests compare the complete outlet against native print intervals, the first positive-peak increment where defined, and the printed-grid trapezoidal volume. Native captures use the executable SHA-256 `10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`; the fixture binds the original report digests.

| Witness | Printed outflow matches | Peak increment | Native peak elevation |
| --- | ---: | ---: | ---: |
| Combined, 30 m pipe at 0.5%, diameter 1.0 m | 49/49 | 5 | 101.80 m |
| Combined holdout, 18 m pipe at 1.5%, diameter 0.8 m | 49/49 | 5 | 101.81 m |
| Linear, 10,000 m³ volume deficit | 49/49 | 7 | Unavailable |
| Linear, equivalent initial elevation | 49/49 | 7 | Separately reported |
| Linear, 100,000 m³ deficit never fills | 49/49 | Undefined | Unavailable |

Both pipe comparators rise above the supplied inlet obvert at 101.00 m and 100.80 m respectively. The production peak elevation rounds to the same native values in both cases. The product diagnostics expose calculated interval state. The native report supplies summary states, not an authenticated interval state series. Generic flag-1 routing, additional outlet groups, drawdown with nonlinear or outlet ratings and compiled execution remain gated. Refs #338 and #340.

## Multiple outlets and advanced drawdown

The reference `python-cmd` backend now supports up to two ordered free spillways and two circular pipe groups on the shared tabulated elevation-storage basis. Contributions are combined in source order on the generated common rating grid. The lowest crest and pipe invert must come first. Each pipe group uses its own geometry and control transition with the source's shared loss coefficients. A flat discharge segment can correspond to a range of storage. The routing midpoint check skips subdivision if this storage ambiguity exceeds the substep residual budget. The exact combined drawdown witness distinguishes this case.

Parametric nonlinear and combined-outlet storage now use the shared fill calculation for volume deficit or initial elevation. For rated storage, the initial-elevation deficit and reported filling storage are relative to the cease-to-flow volume at the lowest outlet. The original inlet remains the reported inlet diagnostic. The nonlinear or tabulated surcharge route uses the inlet after consumption by the deficit.

Eight new prescribed-inflow CMD 6.44 cases each have 49 ordinates. The reference product matches all 392 outflow tokens at native four-decimal precision, with matching first peak increments and trapezoidal volumes within the printed-grid rounding allowance.

| Witnesses | Printed outflow matches |
| --- | ---: |
| Two free weirs near the second crest, then a separate case overtopping both crests | 98/98 |
| Two free weirs and two pipe groups | 49/49 |
| Nonlinear storage, volume and equivalent initial-elevation drawdown | 98/98 |
| One weir and one pipe group, volume and equivalent initial-elevation drawdown | 98/98 |
| Two weirs and two pipe groups with volume drawdown | 49/49 |

The public tests retain report digests and printed outflows for the authored source inputs. Drawdown with weir-only discharge, generic flag-1 execution, more than two outlet groups and the compiled backend remain outside this bounded candidate. Refs #336, #338, #339 and #340.

Windows 10 with CPython 3.14.6 passed Ruff, strict Pyright and 75 focused tests on source and on the isolated wheel. The wheel SHA-256 is `2f28c53ee44c6a25e9de30cb5cd468a23f1c6a065b72073fefdfcdfa228b9c54` and its package-code SHA-256 is `d7ff53c0dd019f2a95f520062f6cfef34c252d90df82486e19ddad8f237cb6b0`. Full-index preflight verified 254 files. All 50 ordinary source and wheel CMD reports agree in full, including 19,550 ordinates, 48 scalar passes and two undefined zero-flow peak times.

## Five outlets, weir drawdown and compiled routing

The fixed-storage candidate now admits up to five ordered spillways and five pipe groups. The source preserves group order and coefficients. The output rating applies each group on the shared elevation grid. The five-combined CMD 6.44 witness reached 101.83 m, above all five spillway crests and all five inlet obverts. Five groups is the validated product limit. Larger group counts remain unqualified.

Weir-only discharge now uses the same fill and surcharge routing as the combined-outlet path. The runtime also supports flag-1 tabulated discharge with strictly increasing stored storage and discharge knots. A repeated storage knot remains an ambiguous inverse relation for this implementation. The new prescribed-inflow kink case reaches both sides of its interior knot, and volume-based and equivalent initial-elevation drawdown cases exercise the same rating.

Seven new native CMD 6.44 cases contribute 343 complete printed-outflow comparisons. They cover five weirs, five weirs and five pipe groups, two forms of weir-only drawdown, and tabulated discharge with zero drawdown and with both drawdown forms. Across all 22 authored witnesses in the fixture, reference and compiled execution each match 1,078 printed native outflows and agree on the complete Python discharge and storage arrays. These are bounded candidate comparisons against retained native print intervals.

The Numba path JIT-compiles the linear or adaptive fixed-storage routing. A rainfall model runs its existing compiled upstream network before the storage. For a prescribed inlet it routes the placed inlet directly. Both paths reuse typed ratings and fill preparation, preserve storage and ordinary print identities, and produce compact diagnostics. The project batch CLI accepts `--cmd-implementation numba` for `python-cmd`; the reference backend stays the default. Multi-storage layouts, first-sample wet inflow and unrelated channel-I/O profiles retain their previous limits.

## Drawdown review corrections

The discharge record now reads the signed drawdown field before scanning for a terminator. A 99 m³ deficit round-trips from either `-99` or `-99.0` for tabulated and parametric source records. A regression also covers the actual annotated formula terminator. [Source review finding](https://github.com/Chain-Frost/pyrorb/pull/369#discussion_r4810786675).

The shared fill calculation emits positive zero when inflow fills the deficit exactly on an output sample. Both backends now report zero surcharge and outflow at that sample, then resume routing the following inflow. The regression uses a 1,800 m³ deficit and 0.5 h interval in the prescribed-inlet project path. Existing native witnesses and accepted numerical profiles are identical to the review baseline. [Routing review finding](https://github.com/Chain-Frost/pyrorb/pull/362#discussion_r4811003455).

Windows with CPython 3.14.6 verified code `42752cf2c062824e79c51e242b150fff461b8e4a` against storage head `4cd84748e4bca5f5b8dacadb49fdd8ed247a4db5`. Repository checks, Ruff and strict Pyright passed. The source suite passed 2,850 tests with 53 optional/environment skips. Focused source and isolated-wheel suites each passed 190 tests with Numba active. Full-index preflight verified 254 files, and all 50 individual ordinary source and wheel reports matched, including 48 reporting-scalar passes and two undefined zero-flow peak times. The wheel SHA-256 is `594874cdfcea9866b6faa05b53afb0cf90a918d765b1811a5013e3225ee2b1a9` and the package-code SHA-256 is `521ab6a249efb1cd4c8868ee07fc7d7a16ae7b554accda5e44c30240d0a14b57`. The regressions are software checks using the existing corpus. PYR4-A can bring the two corrections into the storage stack after review. [Draft PR #373](https://github.com/Chain-Frost/pyrorb/pull/373).

## Retained rainfall comparison and reporting-only elevation tables

The full PYR4 follow-up starts from `f5adbcb8500e09a702566c83d64d5ce5906f6780`. Replayed the earlier rainfall inputs against their retained CMD 6.44 reports, using the current production routing. Each backend matched all 2,211 printed outflows and the first wet peak indices across the 11 successful captures. This includes the steep, collinear and gentle flag-1 tables, the nonlinear flag-0 formula, both drawdown encodings and the insufficient-fill case. The explicit table-overrun refusal remains. Model elapsed time and the one-based native print clock were checked separately. The early single-step comparison receipts above remain historical discriminators.

Two bounded code-16 native controls added the reporting table `(50 m, −10,000 m³)`, `(51 m, 0 m³)`, `(60 m, 3,000,000 m³)` to the same wet input. The table is used for elevations on the original datum. A zero-drawdown S–Q table keeps its existing routing, and a linear S–Q formula with a 10,000 m³ volume deficit keeps its existing fill and routing. Both Python backends match 402/402 printed outflows and the first peak indices across the two controls. Their complete Q, S and calculated H series agree. Peak elevations and storage summaries match native print precision. A reporting table must cover the complete resulting storage trajectory.

| Control | Peak H | Peak S | Max Q error | Signed physical-volume error | Native report SHA-256 |
| --- | ---: | ---: | ---: | ---: | --- |
| Tabulated S–Q, zero drawdown | 52.60 m | 5.35E+05 m³ | 0.0004981 m³/s | −6.0602 m³ (−0.0001175%) | `e56320bf4bdc341eb5b2bade477724265e9a7f92a9dcf2304b131b11a487736c` |
| Linear S–Q, 10,000 m³ volume drawdown | 56.46 m | 1.82E+06 m³ | 0.0004988 m³/s | −0.9208 m³ (−0.0000179%) | `c4d33b40ce78c810046cbbbd790b3b236461bdd256f96bc23d8822e138575a82` |

The retained #197 archive has seven nonempty graphical `#STORAGES` sections. All seven are GE 6.52 and their computational records use outlet flags 2 or 3. Six also contain background assets. The one asset-free original has flag 2 and no retained matched event. The fixed flag-0/1 graphical grammar and directed upstream/downstream binding therefore remain open. An authorised matching nonempty flag-0/1 graphical CATG is the next discriminator. Runtime table cases with a repeated storage knot remain outside the strict-inverse profile. The bounded comparisons await independent review under #336/#337/#340.

Windows CPython 3.11.16 with Numba verified source `258e35f8fc9311b8c4017c082aa5ba31607db06b` on parent `2189a13636af961becc4a798da5eca28e0572fd8`. Repository checks, Ruff and strict Pyright passed. The source suite passed 2,916 tests with 22 skips. The isolated installed wheel passed 83 focused tests. All 14 storage case records, including the overrun refusal, agree across both backends from source and the installed wheel. The 50 individual ordinary CMD reports also agree, with 19,550 matching printed ordinates, 48 scalar passes and the existing two undefined zero-flow peak times. Wheel SHA-256 `0aaa9cbddb3f9fdf572cf3851b69e69ef798d3cec5e936c4f9d6245d78c46582`. Package-code SHA-256 `ceaaa64ddc1df22d9da6754d4c8aab3bc953b3280cb7c31b871f31330121c35f`. [Draft PR #374](https://github.com/Chain-Frost/pyrorb/pull/374).
