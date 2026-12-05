# PYR6-G — bounded MVP candidate acceptance intake

**Status, 6 December 2026:** independent installed-distribution checks complete for v26.12.5.1. Final integrated candidate selection and owner approval remain open. Own #10/#213; coordinate final candidate selection through #1. No publication action, version allocation, release-policy or engine-selection change. The authoritative feature-level record remains [CMD_FEATURE_MATRIX](../CMD_FEATURE_MATRIX.md); this is a release-readiness receipt, not another feature matrix.

## Candidate identities and publication disposition

| Identity | Verified value |
| --- | --- |
| Published version | [v26.12.5.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.12.5.1), tag/source `2e3cc8ed2ea0a21b0eb6403be1f71b37c3317874`, merged #355 |
| Integrated provisional baseline | `4d8967736eb2d05e6121ed679ab0617f4796ab12`, tree `3266ce66b48eaea41291d1c66ef7bc35de319da3`, merged [#400](https://github.com/Chain-Frost/pyrorb/pull/400) |
| Final #400 PR head | `cf1467a2848b53d4d84f0289bbea83ef418d1962`, same tree; [review clear](https://github.com/Chain-Frost/pyrorb/pull/400#issuecomment-7443181250) |
| #400 publication | [47555718644](https://github.com/Chain-Frost/pyrorb/actions/runs/47555718644): eligibility succeeded, log reports PR label or merge marker opt-out; tag/build/publish/release skipped |
| Final MVP candidate | Pending coordinator selection and owner approval; do not claim #400 features are on PyPI |

The [coordinator intake](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7443573065) requests selection after PYR6-B–F dispositions. An eligible future reviewed main merge may use the existing automatic policy. Do not backfill the opted-out #400 commit, manually retry, or designate a final release without the owner decision.

## Publisher receipt

[Publisher 47495896575](https://github.com/Chain-Frost/pyrorb/actions/runs/47495896575), build job 145598836738 and upload job 145599712707: all five jobs successful. Actual upload log records these SHA-256 values, also present in the publish attestation subjects:

| Distribution | SHA-256 |
| --- | --- |
| `pyrorb-26.12.5.1-py3-none-any.whl` | `30b367c223777c33a22e9dd44aa10c4034fa8bd9dd7c20f9888018539df093f2` |
| `pyrorb-26.12.5.1.tar.gz` | `8e742c32ca28f02a651c1df8928f7543f8e914efe58e4a6f77e18554b9fd4879` |

Package-code-v1 SHA-256: `4c9e7c7580464afb9b6510b366dab88d61e2b7c62bef9030d720ba0febe5a346`. The publisher built and inspected both distributions, independently installed each outside the checkout on Linux CPython 3.13.18, verified package version/origin, canonical namespace and py.typed, matching installed code against the exact wheel, base dependencies and mcp/dev/research extras with pip check, 24 direct-STM tests per install and the separately pinned PyRomb writer. Source and isolated-wheel complete CMD probe reports were byte-compared. Twine checks passed before upload. The compiled extra is not included in that publisher extras check; it requires a separately evidenced installed runtime.

## Independent PyPI archive and installed-wheel verification

Downloaded the [version-specific PyPI JSON](https://pypi.org/pypi/pyrorb/26.12.5.1/json) with `curl.exe -fsSL` and fetched both files from its `urls` entries. JSON SHA-256 was `a3651b3be7bbce1c56dc8ca025f3591a5ec8d0bd0798e29475df81cd3c6e7c6e`. The wheel (463,666 bytes) and sdist (734,028 bytes) matched the index sizes and both the index and publisher SHA-256 values above. Neither file was yanked.

- GitHub's tag ref resolves to `2e3cc8ed2ea0a21b0eb6403be1f71b37c3317874`, tree `2ca60449bdf968fd4bbed68e1ec92def1d439fbe`. Compared archive members against raw tagged Git blobs. All 93 canonical package files, including `py.typed` and the reader modules, matched across the wheel, sdist and tag. Independently recomputing the package-code-v1 hash from those bytes yielded `4c9e7c7580464afb9b6510b366dab88d61e2b7c62bef9030d720ba0febe5a346`.
- Audited all 98 wheel files against RECORD with exact SHA-256 and byte size for each file other than RECORD's self-entry, which had blank hash and size. The pure-Python wheel declares `py3-none-any`. The 211 sdist files were tracked source or expected setuptools metadata. Tracked sdist bytes matched the tag except for the publisher's documented version stamp in `pyproject.toml`. The inventory contained no retired namespace, executable, private evidence or bundled external writer.
- Wheel METADATA and sdist PKG-INFO agreed on name/version, Python requirement `>=3.11`, licence, requirements and MCP/dev/research/compiled extras. Requirements matched the index JSON and had no direct URLs. Both archives' `LicenseRef-SUL-1.0` licence file matched the tag byte-for-byte (SHA-256 `73a310b6732d14a636e10a5d6dcf9ca7122ff7870ef06dfa07a872ddb152752a`).
- Downloaded the publisher's `pyrorb-release-receipts` artifact from run [47495896575](https://github.com/Chain-Frost/pyrorb/actions/runs/47495896575). Its source record and SHA256SUMS agree with the tag and both index archives. Both publisher installation receipts identify the same installed code and wheel hash above. The complete 50-case source and installed reports were byte-identical (142,603 bytes each, SHA-256 `727913979a8c3ac14d949f4199e404503f4a55725b1f56a7b8e04d1a9d1df26f`). Reused those reports and the publisher's isolated sdist installation. The existing reports record 50 ordinary printed-Q passes, 19,550 ordinates, 48 reporting passes and two undefined all-zero peak times. Full-population reporting remains incomplete. No local replay of the source qualification.

### Isolated environment and commands

Installed the downloaded wheel in a clean Windows 10 22H2 (build 19045, AMD64) venv using Astral CPython 3.11.16 (MSC 1944, 64-bit) and pip 24.0. Dependencies resolved against the public PyPI index. From scratch outside either checkout, `python -I` loaded `pyrorb` from the venv's `Lib/site-packages`. Verified the wheel again with `verify_installed_wheel` and package code with `identify_implementation`. Both digests matched the archive audit. The retired `runoff_routing` namespace and `ryan_library` were absent. PyRomb was absent before its separate installation. Its installed `direct_url.json` confirmed commit `ecd5caa45e5c9204233d9a793e4cae9656bbe778` and `render_ordered_catg` was callable. Both `pip check` invocations passed, as did direct imports of MCP, SciPy, NumPy, Numba, llvmlite and the canonical reader. The full local `pip freeze --all` is retained with the scratch evidence (SHA-256 `5ad9037b500c5da24f7fb0b86f1d2fba14dd1a19a008b23cdb1f977edd2cd44d`).

The commands below use the venv's interpreter as `python`, with `tag` a detached v26.12.5.1 checkout under the scratch directory. The focused quickstart test from `review` is the only test taken from the #404 checkout.

```powershell
python -I -m pip --isolated install --index-url https://pypi.org/simple './pyrorb-26.12.5.1-py3-none-any.whl[mcp,dev,research,compiled]'
python -I -m pip check
python -I -m pip --isolated install --index-url https://pypi.org/simple -r tag/requirements-catg.txt
python -I -m pip check
python -I -m pip freeze --all
python -I -m pyrorb.regression_dataset preflight tag/tests/fixtures/regression-v1/register.json --set cmd-eligible --full-index --output preflight.json
python -I tag/examples/deterministic_design_workflow.py synthetic-design --initial-loss-mm 1 --continuing-loss-mm-per-hour 0.1 --representative upper_middle --loss-mode project_il_cl
python -I tag/examples/engineering_campaign.py --sources tag/examples --output synthetic-campaign
```

Direct and runtime versions were `typing_extensions==4.16.0`, `mcp==2.3.0`, `build==1.6.1`, `pytest==9.2.0`, `pyright==1.1.414`, `ruff==0.16.6`, `scipy==1.17.1`, `numba==0.65.1`, `numpy==2.4.6`, `llvmlite==0.47.0` and separately pinned `pyromb==0.3.1`. For tests, set `RUNOFF_ENGINE_WHEEL` to the absolute downloaded wheel path and ran each group with `python -I -m pytest -q --import-mode=importlib -o addopts=`. Test paths below are relative to the tag's `tests/` directory unless indicated.

| Group | Selection | Result |
| --- | --- | --- |
| Quickstart, refusals and saved MC | #404's `test_documented_cmd_example_creates_and_routes_from_fresh_directory`; `test_project_batch.py` tests `test_invalid_and_unsupported_events_remain_in_full_reports`, `test_selected_native_fails_explicitly_without_using_python`, `test_no_clobber_and_malformed_configuration_fail_without_artefacts`; `test_engine_contract.py::test_native_without_explicit_config_is_unavailable_and_does_not_fallback`; `test_cmd_engine.py::test_compiled_cmd_missing_dependency_never_falls_back`; `test_monte_carlo_execution.py` tests `test_resume_exact_prefix_without_rerouting_or_weight_change`, `test_materialise_once_and_replay_matches_existing_event_runner`; `test_monte_carlo_integration.py` tests `test_paired_plan_cli_and_saved_worker_resume`, `test_public_engineering_campaign_publication_and_relocation`, `test_public_engineering_campaign_retains_failed_stage_without_publication`; `test_monte_carlo_frequency.py::test_incomplete_explicit_statuses_do_not_become_valid_zero`; all of `test_reporting_conventions.py` and `test_cmd_deviation.py` | 56 passed |
| Compiled CMD | `test_cmd_compiled.py::test_multireach_full_state_and_loss_equivalence`; `test_monte_carlo_execution.py` tests `test_compiled_mc_serial_spawn_resume_and_frequency`, `test_threaded_compiled_preserves_failure_order_and_resume`, `test_conditional_compiled_paired_window` | 4 passed |
| Project editing, import and export | `test_s5_workflow_acceptance.py test_par_project_import.py test_native_export.py -k 'not windows_launcher'` | 79 passed, 4 platform/host skips, 1 stub launcher deselected |
| Deterministic design and writer | `test_arr_design_batch.py` tests `test_public_design_recipe_and_relocated_input_identity`, `test_public_mixed_grid_design_recipe`; `test_rorb_ge_authoring.py` tests `test_pyromb_modern_ordered_code_two_fi_and_physical_lengths`, `test_pyromb_writer_rejects_unrepresentable_reach_precision` | 4 passed |

### Installed workflow results

The explicit-event quickstart ran in a fresh sibling directory to the tag checkout.

```powershell
python -I ../tag/examples/create_cmd_project.py
python -I -m pyrorb.project_json validate cmd-example-project.json
python -I -m pyrorb.project_json run cmd-example-project.json cmd-example-result.json
python -I -m pyrorb.project_batch cmd-example-project.json mvp-results --events ../tag/examples/mvp-events.json
python -I -m pyrorb.project_batch cmd-example-project.json eng-results --events ../tag/examples/mvp-events.json --engine python --numerical-profile engineering-v1
python -I -m pyrorb.project_batch cmd-example-project.json mixed --events ../tag/examples/mvp-events-with-failure.json
```

- Full-index preflight verified all 50 registered CMD cases and 254 files on the actual tag checkout.
- The matching-tag quickstart ran `create_cmd_project.py` once, `project_json validate` and `project_json run` with fresh output, then `project_batch --events ...` on each supplied event file. Validation returned `structural_only`; the default single event returned `computed_unvalidated`. The default CMD and explicit `--engine python --numerical-profile engineering-v1` batches each wrote ordered JSON/CSV/text for `base`, `wet`, `higher_loss`. The intentional mixed batch returned exit 2 and preserved `base` and `wet` around `unsupported_source_order` (`unsupported_feature`). Attempting to overwrite the single-event result returned exit 2 and preserved its SHA-256. Invalid event and unavailable native configuration remained explicit without fallback. Verified the existing #404 documentation correction for the package CLI: `project_json --help` returns usage and exit 2, and `monte_carlo_execution --help` returns 0.
- The deterministic example completed all 20 events (ten each for 60 and 120 minutes). At `print_1` and 1% AEP the engineering selection chose 60 minutes, median peak 4.824010372161865 m³/s, and actual upper-middle TP02 (`arr-d60-a01-tp02`). Export index SHA-256 was `7afe50a0a9a38a2b00c985cffab877cec110c8fdf436f0cb2ea2db9c3fa7447a`. The generated-input, routed-native and native selection claims remain unassessed.
- The paired-loss campaign produced the ordered base, near and far design scenarios. For base only, `IL1_CL0p1` and `IL3_CL0p2` completed six events each, with shared draw population `6f3a1f6ec33722968e23de718ddf1419e729beaf3118fc7bdf11fb04054ede61` and distinct case populations, plan IDs and event identities. Rehashed all 83 files in the publication index (index SHA-256 `2601a067dde419d4c16f15a5829ce6d289e9c9d4eadccdf798dd33d1cf99bc9f`). Both case frequency summaries reported `incomplete` and retained N/A at 1% and 2% AEP due to unresolved probability mass. Checkpoint/resume and replay tests preserved the selected backend, event order, weights and saved identity. Failed-stage, collision and relocation controls passed.
- Reporting tests preserved the native inclusive sample-volume convention and the physical trapezoidal volume as distinct fields and preserved raw reporting clocks. This bounded synthetic workflow and the retained regression receipts establish software behaviour. Native parity for new profiles, physical conservation, statistical convergence and annual flood-frequency use remain separately qualified.

## Integrated software candidate: reused exact-tree checks

[Final PR quality 47553529901](https://github.com/Chain-Frost/pyrorb/actions/runs/47553529901) and [main quality 47554965449](https://github.com/Chain-Frost/pyrorb/actions/runs/47554965449) passed. Main CI Windows 3.11: 2,942 source tests passed, 77 skipped; Windows 3.14: 2,928 passed, 91 skipped. The skipped optional/native controls are not passes. Both lanes verified source/wheel full CMD reports, mixed-grid selection, RecIFD, area-free channel, representative reports, API/CLI smoke and partial-failure results. Main CI artifacts are development builds, not publishable/index artifacts.

| Main CI build | Wheel SHA-256 | sdist SHA-256 |
| --- | --- | --- |
| 3.11 | `83d16fc015234d4ecaa16983a0b2d1258c65ebea25acd12c9f6738bb682d1cda` | `81304ff99a67f21e8ed314fe3f3aaa2411f6da3b272fd846ab85438cf7e959b0` |
| 3.14 | `6231b75b7bf5512161c7c85d4f55334ce0dde80c93bc2eb1f96a19bea5582666` | `4f0c475049eac8fa1987009322a02b48291547fb794bebf05e0fa92fb5afb7a4` |

Package-code-v1 SHA-256: `52d3a383af9657e5c0685f21932d1f5012c0896a948ef5c1aa4077bf62fc0014`. The exact-tree PR 3.11 compiled qualification ran 118 source and 118 installed-wheel tests, both passed. [Retained compiled artifact](https://github.com/Chain-Frost/pyrorb/actions/runs/47553529901/artifacts/15947596158) ZIP SHA-256 `a9d89da7fd67c6f9c11926dae96e834755bc23817466f516edb1ec28f6b7c910`; ZIP digest is not the wheel digest. Main CI intentionally did not rerun the opt-in compiled step.

The existing probe ran all 50 ordinary original CMD comparisons (19,550 Q ordinates), with 48 reporting passes and two undefined all-zero peak-time incompletes. CI compares complete source/installed JSON byte hashes, not just the counts. This is software regression evidence using retained authentic inputs, not new native executions, complete CMD equivalence or independent physical conservation.

## Proposed bounded MVP statement

Installable Python 3.11–3.14 package on Linux/Windows; CLI, Python API, supported RORB text-file imports/exports and typed JSON only. Use the temporary project default python-cmd/cmd-6.44 with reference implementation; explicit independent python/engineering-v1 (and separately bounded conservative candidate) and optional local rorb-cmd are not interchangeable. Engine-less schema-1 retains historical python; never silently migrate explicit selections. No private checkout or native executable required for ordinary use.

| Workflow | Existing evidence and user entry point | Proposed claim |
| --- | --- | --- |
| Create/validate/edit/import/export | [Quickstart](../QUICKSTART.md), [typed editing](../TYPED_PROJECT_EDITING.md), [PAR import](../PAR_PROJECTS.md), [S5 acceptance](../S5_INTEROPERABILITY.md); installed CI test_s5_workflow_acceptance | Admitted graphical CATG/STM/CMD PAR and typed projects; optional separately pinned PyRomb for edited CATG writing |
| Single and ordered events, multiple sites | [batch workflow](../PROJECT_BATCH_MVP.md), engine and batch installed checks | Full selected-engine hydrographs, ordered JSON/CSV/text, explicit site binding and event failures |
| Storage and network controls | [single matrix](../CMD_FEATURE_MATRIX.md), [fixed storage](2026-12-05-pyr5-fixed-storage.md), [mixed storage](2026-12-05-pyr5-mixed-storage-controls.md), [area-free networks](2026-12-05-pyr5-river-reservoir.md) | #400 integrated supported finite profiles only; not all CATG layouts/combinations and not in v26.12.5.1 |
| ARR design and ensembles | [design](../ARR_DESIGN_BATCH.md), [summary](../ARR_DETERMINISTIC_RESULTS.md), installed design and RecIFD checks | Explicit source/probability/pattern/loss/ARF domains, engineering selection from complete comparable cells |
| Multiple durations and paired fixed losses | [deterministic example](../../examples/deterministic_design_workflow.py), [campaign](../ENGINEERING_WORKFLOW.md), [paired loss receipt](2026-12-04-issue313-paired-loss-cases.md); #355 released | Engineering maximum median across durations, explicit lower/upper-middle actual member; ordered fixed pairs share draws, not event IDs or independent replicates |
| MC execution/checkpoint/frequency | [MC execution](../MONTE_CARLO_EXECUTION.md), [frequency](../MONTE_CARLO_FREQUENCY.md), existing source/wheel integration and representative tests | Saved and in-memory finite-population computation, restart/replay, conditional frequency and explicit incomplete/missing mass; scientific use provisional |
| Reference and compiled backends | [engines](../ENGINES.md), [compiled execution](../MONTE_CARLO_EXECUTION.md#explicit-compiled-cmd-execution), exact-tree compiled CI | Opt-in Numba for qualified supported profiles only; no fallback, native executable not bundled |
| Refusals | Installed partial batch and invalid-event checks, engine contract and project validation tests | Explicit invalid, unsupported, unavailable and incomplete outcomes; non-success aggregate where required; no fabricated hydrograph or quantile |

## Executable documentation check

The checkpoint [#404](https://github.com/Chain-Frost/pyrorb/pull/404) head `f0a3b6366f77ac4adea3df18dc35b5e6bf8a53f9` passed [Windows Python 3.11 quality 47557084620](https://github.com/Chain-Frost/pyrorb/actions/runs/47557084620) and [exact-head Codex review](https://github.com/Chain-Frost/pyrorb/pull/404#issuecomment-7443672914) completed with no findings. No formal approval was recorded. The quickstart test passed again against the installed index wheel. The archive carries the older tagged README wording, including the pre-pairing description and the project JSON help invocation. #404 corrects these on the proposed documentation branch. The installed checks found no further test or product defect requiring changes to #404 beyond this receipt. Quality and independent review of the receipt commit are tracked on the draft PR.

## Remaining release gates and external limitations

- [ ] Coordinator selects exact final candidate after #1/PYR6-B–F dispositions, without claiming any unmerged work.
- [ ] Owner approves the bounded MVP scope, exclusions and final designation; no universal CMD/MC claim.
- [x] Audit the currently published release and current integrated baseline, including skipped publisher.
- [x] Independently verify the v26.12.5.1 index downloads, archive contents, installed extras including compiled CMD, and bounded installed workflows. Reuse the matching publisher sdist and complete source/installed-wheel report receipts.
- [ ] Final artifact installed workflow and full source/installed report acceptance, including examples and explicit refusals; reuse existing exact-tree evidence when identities agree. Record final SHA/version/wheel/sdist hashes and actual environment. The #400 main quality builds are development artifacts, and the #400 publication intentionally opted out. Final qualification awaits the coordinator-selected revision and its exact distribution.
- [ ] Exact documentation PR quality and independent review; resolve findings. Reconcile final public claims with selected candidate.
- [ ] Owner-authorised routine eligible release (if needed) under unchanged quality-gated Trusted Publishing; confirm actual index distribution and tag before final designation.

The two published/supported saved DESIGN profiles do not establish broad RORBwin PAR admission (0/174 originals in the retained audit); CATG typed admission is 26/47 on the earlier #322 population, not new #400 original-cohort evidence. Broader #197/#144 belongs to PYR6-B. Unqualified mixed-routing combinations #396/#397 belong to C; nonlinear storage continuity #395/#103 belongs to D, and the +208.686 m³ deep-storage and +479.313 m³ mixed-outlet adverse audits are not resolved by matching printed endpoints. Native inclusive reported volumes and physical integrated volumes are separate. E owns #329/#150 statistical qualification, including the retained adverse frequent-tail and missing 50% result. F owns #323/#273/#152 native rainfall/preburst/ARF/representative limitations. The K4 five primary points passed the finite ±10% screen, but 0.5 EY differs +49.2%, native independence/precision and annual applicability remain inconclusive. Do not promote provisional MC or partial support to scientifically accepted annual flood estimates.

Full CMD #5, wider independent accuracy #4, broader source/project #3/#7, native preparation #8, MC science #9/#148/#228, advanced or unsupported #114–#118/#63 and general GUI/RORBwin authoring are not blanket blockers **if explicitly excluded from the owner's selected MVP scope**. A defect in a claimed ordinary workflow, incorrect/missing result or silent engine substitution, inaccurate installation instructions, missing required artifact/provenance/quality or review, or unresolved evidence needed for a claimed feature **is** an MVP blocker. Native or physical claims require their own evidence. Historical performance #265 is 800,000 in 504.871343 s on its documented runtime, not a new candidate benchmark. No new native or performance campaign is necessary for this documentation receipt.

Keep #10 and #213 open until owner scope/designation and exact final artifact checks are satisfied. Record any newly identified defects against their existing issue; do not close independent science trackers merely because a software release is selected.
