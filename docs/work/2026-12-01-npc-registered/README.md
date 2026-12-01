# NP-C registered engineering comparison, 1 December 2026

NP-E review requested on #301 and #4. Provisional #301 source `ad4f8a166f515063cfcb637651ac90836434eb8a`, tree `7edd6497282a1c1c331e9030806b95f491eab70e`, includes accepted #302 `9d3ff3fed1349f8ac639a0ea8551bdc1097495cc`. NP-A's final integration designation is pending. #301 quality run 46570153900 stopped at Ruff FURB157 before tests. This receipt covers the registered-case slice only.

CPython 3.14.6, Windows 10 x64 build 19045. Preflight verified 50/50 selected cases and 254 indexed files. Explicit engine selection was `python/engineering-v1` in every stored project and outcome. All three arms returned 50 computed_unvalidated, zero unsupported, refused, failed or indeterminate executions. The 19,550 printed CMD ordinates, original Inc/Time strings, source and model identities, candidate elapsed clocks, full engineering outputs and scalar selectors are preserved per case. Six authenticated site mappings and 44 unverified mappings are marked below. The latter comparisons associate the unique terminal code 7 with Hyd001 by source order only. Numerical acceptance remains unassessed for every case.

## Runtime and equality receipts

| Arm | Source SHA | Wheel SHA-256 | Package-code-v1 SHA-256 | SHA-256 of uncompressed execution records |
|---|---|---|---|---|
| reference | `8019e06a541767ec0050f9501e03c57ddb9ef810` | `feeab3276aa6176a5b331e9a9ada66d793f8ee55e540463e6c2d6831af40ec6e` | `9ff0b70e98f79a93f98178203317cf3ac334e30b909205e1299fb505987cc44b` | `8fa1f363809ad1b305193875487d4be471d075c1d9b6cc2fec64707592bb5615` |
| source | `ad4f8a166f515063cfcb637651ac90836434eb8a` | `source` | `66f66a6bb8445949670d819e8b6098981c2a2af49c665ed5a85aab57e4da5485` | `e977686d2059745a7b7dfedf1820a1ab807024a1b326e68fc8732dca5aaa7c54` |
| candidate | `ad4f8a166f515063cfcb637651ac90836434eb8a` | `697782b427c3fa132c62ef82943cf9b10ccccf78f485e65529dc206e7ddb6fc4` | `66f66a6bb8445949670d819e8b6098981c2a2af49c665ed5a85aab57e4da5485` | `9564ae79b124a62fa2be389e680cbdee511ecfac81e0530f179b9664734307c2` |

[Full engineering records](engineering.json.gz) contain the candidate-wheel arm. The three executions were compared in full. Replacing only outcome.verified_wheel_sha256 and outcome.implementation_revision with the corresponding arm's values recreates each exact uncompressed receipt above (source wheel field is JSON null, revision prefix is package-code-v1-sha256:). Serialization was Python json.dumps with sort_keys=True, allow_nan=False and separators=(",",":") encoded as UTF-8 without a trailing newline.

[Compatible probe records](compatible.json.gz) contain the complete equal source/wheel reports from cmd_public_probe.py. All 50 printed-Q comparisons passed. The scalar comparator reported 48 passes and two incomplete zero-flow peak times. These results apply to python-cmd. Engineering zero-flow cases retain their original native scalar tokens and arithmetic first-maximum index, with undefined physical peak time and undefined zero-denominator percentages.

## Execution

Commands below use the run's working directory E:/LocalResearch/np-c-301-evidence, with source at E:/LocalResearch/np-c-301-ad4f8a1. The reference wheel came from the retained #290 artifact. Each capture started a fresh isolated interpreter outside the checkout and asserted the resolved pyrorb.__file__ lay beneath the selected import directory. Observed module paths ended in src/pyrorb/__init__.py for source and reference/pyrorb/__init__.py or candidate/pyrorb/__init__.py under the evidence directory for target installs. Full reference/candidate input fixture trees were identical in Git.

~~~powershell
uv venv --python 3.14 env
uv pip install --python env/Scripts/python.exe typing_extensions setuptools wheel pytest build
env/Scripts/python -I -m build --wheel --no-isolation --outdir wheels E:/LocalResearch/np-c-301-ad4f8a1
uv pip install --python env/Scripts/python.exe --no-deps --target candidate (Get-Item wheels/*.whl).FullName
uv pip install --python env/Scripts/python.exe --no-deps --target reference (Get-Item E:/LocalResearch/pyrorb-265-target-8019e06/artifact/dist/*.whl).FullName
$rt='E:/LocalResearch/np-c-301-ad4f8a1'
env/Scripts/python -I -c "import sys,runpy;sys.path.insert(0,'$rt/src');runpy.run_module('pyrorb.regression_dataset',run_name='__main__')" preflight "$rt/tests/fixtures/regression-v1/register.json" --set cmd-eligible --full-index --output preflight.json
env/Scripts/python -I capture.py source
env/Scripts/python -I capture.py candidate
env/Scripts/python -I capture.py reference
env/Scripts/python -I compare.py
~~~

capture.py and compare.py were local evidence-session transcripts calling the existing APIs. For every cmd-eligible register entry the session loaded original bytes with cmd_public_probe._original_source, created the legacy-file Project, called run_engine_project, read the authenticated report with regression_dataset._reference and bind_scalars, and applied assess_cmd_deviation on the original model grid. It checked project, model, source hashes, stored/effective selection, event, controls, sole terminal print, row count and elapsed timestep. A Python return-event observer collected actual route_reach inputs and outputs by ordered control and passed them to audit_reach_balance. Each step, coefficient, initial/final storage, flux and residual is retained. No routing call was substituted. Candidate source and installed runs also executed cmd_public_probe.py via isolated runpy and ran pytest -q on test_python96_original_deviation.py, test_cmd_deviation.py and test_reach_analysis.py (31 passed per arm).

## Engineering results

Over 434 routed reaches and 174,820 reach intervals, maximum absolute per-reach closure residual was 3.97808e-6 m3 and maximum per-step residual 5.44765e-7 m3. These are engineering continuity checks. The native reports do not provide equivalent internal storage trajectories. No attribution to a native defect, change of tolerances, or general physical validation follows. The separately completed N-03 refusals concern a different population. #6 stays closed, #148 frozen, #290 with PERF-CLOSE.

Each row computed_unvalidated. Signed differences are engineering minus original printed CMD. Q max and RMS percentages use the CMD peak. Volume uses a physical trapezoidal integral on each complete model grid. Native inclusive reported volumes remain separate in the packet. The 48 nonzero peak indices match. A dash indicates an undefined percentage. Full precision, indices, clocks and absolute metrics are in engineering.json.gz.

| Case | Physical site | Rows | Peak difference % | Max Q % | RMS Q % | Volume difference % |
|---|---|---:|---:|---:|---:|---:|
| review-design-baseline | unverified | 201 | -0.010752 | 0.119360 | 0.041017 | -0.265336 |
| review-ensemble-tp10 | unverified | 201 | 0.143962 | 0.178671 | 0.033886 | -0.193099 |
| review-ensemble-tp1 | unverified | 201 | 0.004241 | 0.326174 | 0.104369 | -0.758419 |
| review-ensemble-tp2 | unverified | 201 | 0.047208 | 0.177728 | 0.054080 | -0.372440 |
| review-ensemble-tp3 | unverified | 201 | 0.005309 | 0.141847 | 0.030758 | -0.173304 |
| review-ensemble-tp4 | unverified | 201 | -0.083727 | 0.160869 | 0.043146 | -0.501025 |
| review-ensemble-tp5 | unverified | 201 | 0.112511 | 0.180524 | 0.042802 | -0.282710 |
| review-ensemble-tp6 | unverified | 201 | 0.112897 | 0.112967 | 0.034062 | -0.219310 |
| review-ensemble-tp7 | unverified | 201 | 0.063681 | 0.124456 | 0.039370 | -0.154467 |
| review-ensemble-tp8 | unverified | 201 | 0.124920 | 0.169757 | 0.044903 | -0.383308 |
| review-ensemble-tp9 | unverified | 201 | 0.052811 | 0.180224 | 0.048731 | -0.437484 |
| timestep-design-baseline-f2 | unverified | 401 | -0.025384 | 0.122402 | 0.042661 | -0.348242 |
| timestep-design-baseline-f4 | unverified | 801 | -0.031798 | 0.125612 | 0.046286 | -0.387465 |
| timestep-ensemble-tp1-f2 | unverified | 401 | 0.020935 | 0.333092 | 0.107585 | -0.789461 |
| timestep-ensemble-tp1-f4 | unverified | 801 | 0.020590 | 0.335303 | 0.108971 | -0.804080 |
| timestep-ensemble-tp10-f2 | unverified | 401 | 0.008431 | 0.108359 | 0.031068 | -0.326809 |
| timestep-ensemble-tp10-f4 | unverified | 801 | -0.050179 | 0.115399 | 0.035275 | -0.397271 |
| timestep-ensemble-tp2-f2 | unverified | 401 | 0.009251 | 0.185701 | 0.053957 | -0.430381 |
| timestep-ensemble-tp2-f4 | unverified | 801 | -0.001274 | 0.189148 | 0.056006 | -0.467764 |
| timestep-ensemble-tp3-f2 | unverified | 401 | -0.009189 | 0.099512 | 0.030073 | -0.238114 |
| timestep-ensemble-tp3-f4 | unverified | 801 | -0.028907 | 0.103742 | 0.032607 | -0.277262 |
| timestep-ensemble-tp4-f2 | unverified | 401 | -0.106552 | 0.220646 | 0.054067 | -0.657288 |
| timestep-ensemble-tp4-f4 | unverified | 801 | -0.186095 | 0.239056 | 0.059375 | -0.726652 |
| timestep-ensemble-tp5-f2 | unverified | 401 | 0.017969 | 0.135586 | 0.040745 | -0.379657 |
| timestep-ensemble-tp5-f4 | unverified | 801 | -0.018762 | 0.140251 | 0.042995 | -0.421258 |
| timestep-ensemble-tp6-f2 | unverified | 401 | 0.030648 | 0.126930 | 0.034662 | -0.319940 |
| timestep-ensemble-tp6-f4 | unverified | 801 | -0.026449 | 0.134009 | 0.037602 | -0.396436 |
| timestep-ensemble-tp7-f2 | unverified | 401 | 0.010353 | 0.138741 | 0.040722 | -0.226578 |
| timestep-ensemble-tp7-f4 | unverified | 801 | -0.034996 | 0.145993 | 0.043379 | -0.276494 |
| timestep-ensemble-tp8-f2 | unverified | 401 | 0.056006 | 0.203791 | 0.055120 | -0.532835 |
| timestep-ensemble-tp8-f4 | unverified | 801 | -0.027070 | 0.208933 | 0.054021 | -0.565046 |
| timestep-ensemble-tp9-f2 | unverified | 401 | 0.085614 | 0.167140 | 0.046923 | -0.415362 |
| timestep-ensemble-tp9-f4 | unverified | 801 | 0.018376 | 0.177010 | 0.048825 | -0.506308 |
| zero-loss-ensemble-tp9-f1 | unverified | 201 | 0.033096 | 0.108451 | 0.023631 | -0.045573 |
| zero-loss-ensemble-tp9-f2 | unverified | 401 | -0.010258 | 0.083784 | 0.026511 | -0.177190 |
| zero-loss-ensemble-tp9-f4 | unverified | 801 | -0.054303 | 0.130764 | 0.030525 | -0.211994 |
| failure-baseline-after | unverified | 301 | -0.027613 | 0.058509 | 0.019466 | -0.163797 |
| failure-baseline-before | unverified | 301 | -0.027613 | 0.058509 | 0.019466 | -0.163797 |
| fig67-ilcl-confirmed | unverified | 301 | -0.027613 | 0.058509 | 0.019466 | -0.163797 |
| fig67-ilcl-low | unverified | 301 | -0.009685 | 0.051217 | 0.017196 | -0.128623 |
| fig67-ilcl-probe | unverified | 301 | -0.027613 | 0.058509 | 0.019466 | -0.163797 |
| fig67-zero | unverified | 301 | - | - | - | - |
| wheel-ilcl-confirmed | unverified | 301 | -0.027613 | 0.058509 | 0.019466 | -0.163797 |
| wheel-zero | unverified | 301 | - | - | - | - |
| H1-three-source-asymmetric | authenticated | 33 | 0.019023 | 0.236151 | 0.151303 | -0.363672 |
| H2-four-source-nested-odd-rain | authenticated | 49 | 0.038330 | 0.245415 | 0.149963 | -0.471155 |
| H3-single-source-equality-chain | authenticated | 41 | 0.047015 | 0.198063 | 0.127377 | -0.269903 |
| N4-six-source-serial-nested | authenticated | 73 | 0.095811 | 0.156385 | 0.078372 | -0.338015 |
| pyromb-pr2-full | authenticated | 49 | 0.117426 | 0.158480 | 0.038478 | 0.057179 |
| pyromb-novel-storm | authenticated | 61 | 0.012786 | 0.115002 | 0.051342 | -0.219011 |
