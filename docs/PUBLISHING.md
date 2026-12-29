# PyRORB publication preparation

**Status: preliminary publication complete; final MVP release remains gated.** [preliminary v26.11.24.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.11.24.1) was published from the exact #220 merge `72d0d72154da7f63e5e7c907e1efce435afcac17`. [successful upload, release and publisher-disable run](https://github.com/Chain-Frost/pyrorb/actions/runs/45392180579) passed. #215 preparation, #230 metadata separation and #233 reader transfer are merged. [Issue #213](https://github.com/Chain-Frost/pyrorb/issues/213) owns remaining release work under [#10](https://github.com/Chain-Frost/pyrorb/issues/10).

The first-project implementation of `publish.yml` was consumed and disabled.
The owner selected a normal replacement at the **same filename** in #254 and subsequently authorised automatic initiation after successful current-main quality. Do not enable the historical workflow or reuse its vacancy trigger or old enable variable. After the automatic replacement is reviewed and merged, enable the updated workflow once if it remains disabled.
The [old inert template](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/packaging/pypi/publish.yml.in) is historical only.

## Agreed identity

| Surface | Value |
| --- | --- |
| Display name | PyRORB |
| GitHub repository | `Chain-Frost/pyrorb` |
| Distribution name | `pyrorb` (PyPI normalises `PyRORB` to the same name) |
| Python import namespace | `pyrorb` |
| Existing module CLI entry points | `python -m pyrorb.<module>` |
| Publishing workflow filename | `publish.yml` |
| Publishing environment | `pypi` |

The owner-directed clean import rename (#266/#270) is integrated on main. The `runoff_routing` package and its old module entry points are intentionally removed; no compatibility shim or new CLI executable is provided. Serialized format identifiers, fixture bytes and established provenance domains remain unchanged. The [quickstart](QUICKSTART.md) documents the available module commands.

## Final MVP release gates

The development checkout retains `0.0.0.dev0`. The preliminary release used the owner-approved Australia/Perth YY.M.D.N convention; the normal workflow uses the same version allocator for a selected bounded software release. Final scientific MVP scope remains separate.

The canonical reader ownership transfer under [#231](https://github.com/Chain-Frost/pyrorb/issues/231) removes the final GitHub archive requirement; the six reader modules are part of the PyRORB distribution. PYR13 bundles a reviewed CATG-only snapshot of the pinned PyRomb renderer, with the original MIT licence in distribution licence files and no external Git dependency. No `ryan-rorb-readers` distribution, ryan-tools release or separate reader publisher is needed for PyRORB. PyPI rejects direct URL requirements in uploaded metadata, including extras and inactive markers.

Qualify the migrated canonical source, wheel and sdist reader APIs (including merged #203 site binding), all remaining published extras (MCP, dev, research and the separately opt-in compiled extra where available), and the bundled PyRomb writer in a clean base installation. Preserve the existing numerical and source contracts. Do not execute the superseded standalone reader publisher. Ryan-tools dependency reversal [ryan-tools #340](https://github.com/Chain-Frost/ryan-tools/issues/340) is complete through [merged ryan-tools PR #344](https://github.com/Chain-Frost/ryan-tools/pull/344); [downstream main-push CI](https://github.com/Chain-Frost/ryan-tools/actions/runs/45960809675) and the normal [ryan-tools v26.11.27.1](https://github.com/Chain-Frost/ryan-tools/releases/tag/v26.11.27.1) publication passed. #231 and downstream #337 are closed. No standalone reader upload; routine PyRORB releases are authorised automatically after successful exact-main quality under the reviewed publication policy.

The preliminary run qualified and uploaded its exact wheel/sdist, including isolated installs and protected OIDC upload. For the final MVP, select the integrated revision and supported claims; review dependency APIs/extras, licence/provenance, contents and exact artifact metadata, clean index-backed installation, source/installed-wheel evidence and supported platform/interpreter boundaries. Ordinary PRs run Python 3.11; main runs 3.11 and 3.14 before release; 3.12/3.13 remain supported. Obtain separate owner approval for any new publishing policy and final scientific MVP designation; routine bounded software releases use the approved automatic policy. The [compatibility qualifications](COMPATIBILITY.md), [feature matrix](CMD_FEATURE_MATRIX.md) and [status](STATUS.md) define the bounded numerical scope.

## Normal automatic release

The [30 November 2026 owner decision](https://github.com/Chain-Frost/pyrorb/issues/213#issuecomment-7278896821) accepts downstream import breakage. Do not hold a routine PyRORB release for migration of ryan-tools, PMP Toolkit or other callers. Notify affected consumers; migration and their installed acceptance remain their follow-up work. The automatic publication safeguards below are unchanged. Do not rewrite a skipped merge or bypass its immutable opt-out; use the next eligible, independently reviewed PR and successful exact-main quality run.

For a PR requiring the optional compiled backend qualification, include `[compiled check]` in the PR title when opening it. The existing Windows 3.11 PR quality job then also installs the compiled extra, checks the actual source/wheel implementation identity and runs bounded compiled kernel, spawn/replay, producer-window and checkpoint controls against source and the already built isolated wheel. This adds no ordinary PR or main matrix lane and runs no native executable or performance campaign. Check the step result explicitly before integrating that PR.

The owner selected reuse of the existing PyPI Trusted Publisher
(`Chain-Frost` / `pyrorb` / `publish.yml` / `pypi`) and Australia/Perth
YY.M.D.N calendar version allocator. A successful publisher workflow may intentionally skip every build/upload step; verify the eligibility result and actual tag/artifacts, not its green conclusion alone. #400 is such an opt-out; the [candidate acceptance record](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-06-pyr6-mvp-acceptance.md) distinguishes this from the preceding published release. Routine eligible releases no longer require
a deployment reviewer under the owner-approved unattended policy. The existing
`pypi` environment must have no required-reviewer rule, exactly one deployment
branch policy (`main`, type branch), and administrator bypass disabled. Both
build and upload check this configuration. No new publisher, secret, enable
variable or manual version, commit or CI-run input is needed.

Once the reviewed workflow is merged and enabled, a completed successful
`Windows quality` main-push run automatically initiates publication. Both
Python 3.11 and 3.14 lanes and their required aggregate must pass for the exact
current main revision. Only a completed PR merge into main is eligible; failed,
cancelled, fork/PR, stale and direct-push runs do not release. The workflow
checks the upstream run identity and selects that exact source, rather than
using the default-branch SHA alone or consuming artifacts from another run.

To opt out, apply the **`skip-release`** label to the PR before merging or include
**`[skip release]`** in its final merge commit message (case-insensitive).
The workflow checks these before build, tag and upload. A label applied after
upload cannot undo publication. The immutable merge-commit marker is the durable
opt-out. Manual dispatch on main remains an optional recovery/initialisation
entry point under the same current-main, merged-PR, opt-out, quality and
duplicate-source checks; it is not required for normal releases and does not
override a skip. Enable the reviewed replacement once if disabled by the
historical one-shot release. If its first CI completion occurred while disabled,
dispatch once on the eligible current main after enabling, or allow the next
eligible merge to initiate automatically. Do not backfill previous commits.

The build checks wheel/sdist metadata, independently installed base and extras,
direct-depth STM controls and rainfall export, the separately pinned writer,
and complete source/installed-wheel regression reports. Only the checked
distribution pair reaches the protected OIDC upload job. Release tags are
allocated from the unused calendar version history and created at the exact
checked source. Existing calendar tags on the same source prevent duplicate
allocation, including if a prior upload failed; inspect the reserved tag and
PyPI before authorising any separate recovery. Main/source, CI, opt-out,
environment and version checks fail closed before upload. The `pypi` deployment
proceeds automatically once the required configuration is confirmed. A GitHub
Release follows successful PyPI upload. No automatic retry or re-upload on workflow rerun; the
concurrency group serialises publication. If main advances during a run, the
stale candidate does not upload.

### One-time transition from required reviewers

Let any in-flight publication finish with its original workflow and environment
intact. Merge the reviewed policy change only when no publication is in flight.
Use `skip-release` and the immutable `[skip release]` squash marker for a
policy-only transition without outstanding software to release. In repository
Settings → Environments → `pypi`, clear Required reviewers and save protection
rules. Preserve the environment, sole `main` branch policy (not a tag or wildcard),
disabled administrator bypass and existing PyPI Trusted Publisher. Verify the
environment and branch policies before the next eligible successful main CI
completion or guarded manual initiation. The old workflow checks for the sole
owner reviewer, so changing that rule during an existing upload would fail it.
The new workflow fails before tagging if settings are not updated. Do not delete
the environment, bypass guards or retry uploads. See [GitHub environment settings](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments).

The bounded software release includes merged #252 direct-depth STM and
#253 rainfall export. Final scientific/full-CMD MVP acceptance remains distinct;
subsequent ryan-tools migration requires the verified published API, not a Git
URL.

## Offline readiness check

[`check_release.py`](../repo-scripts/check_release.py) reads files only. It uses `packaging` to parse requirements and versions and never contacts an index, installs a dependency, launches a native engine or uploads a file. Install release tooling in a development environment:

```sh
python -m pip install build packaging twine
```

A source-only preflight reports the current blockers. This illustrative tag is expected to fail against the unchanged bootstrap version; it is not a selected version or release instruction:

```sh
python repo-scripts/check_release.py --tag v0.1.0a1
```

After an explicitly selected version and dependency update, build into a **new, empty directory outside the repository** and inspect that exact pair. Replace `../pyrorb-release-artifacts` if it already exists; do not mix older builds with a candidate or silently clear another working directory.

```sh
python -m build --outdir ../pyrorb-release-artifacts
python -m twine check --strict ../pyrorb-release-artifacts/*
python repo-scripts/check_release.py --tag v0.1.0a1 --dist ../pyrorb-release-artifacts
```

The checker enforces:

- Normalised distribution name `pyrorb`, an explicitly non-bootstrap version, no PyPI-ineligible local version suffix, and the exact `v<version>` tag spelling.
- No direct-URL requirement in **any** source dependency group or built `Requires-Dist`, regardless of extra or environment marker.
- Exactly one wheel and one `.tar.gz` sdist with no other entries in the upload directory.
- Both artifact filenames and internal `METADATA`/`PKG-INFO` agree with the selected name/tag; built versions agree with source. The wheel's `.dist-info` directory must match the wheel filename's distribution/version identity, allowing equivalent historical name/version normalisation.
- Exactly one supported core `Metadata-Version` (currently defined through 2.6), `Name` and `Version` in each built artifact. Missing/duplicate/unsupported versions and detected malformed metadata headers are blocked; unknown future formats must be reviewed before admission.
- Static release identity/dependency fields and declared extras matching source. Parsed PEP 508 `Requires-Dist` entries in **each** artifact must also match the source dependency inventory (including optional-extra and environment markers) after name/extra normalisation; matching wheel and sdist metadata cannot mask shared dependency drift.

The source-only mode explicitly reports that artifacts were not checked. The source-to-artifact comparison is deliberately conservative about marker representation; review any backend-specific marker transformations during final package qualification rather than bypassing a mismatch. Archive metadata is inspected without extracting files. This is a bounded packaging gate: it does not check whether named dependencies exist on PyPI, qualify dependency behaviour, validate the licence, prove reproducibility, inspect every package member or replace [source/installed-wheel acceptance](REGRESSION_DATASET.md#portable-offline-vm-target-installation). `twine check --strict` adds distribution metadata and long-description validation. A later clean install must actually resolve the selected published dependencies.

## Historical one-shot automated PyPI test release (#220, completed)

The one-shot release was eligible only for the first-attempt successful main quality run of the exact #220 squash merge with its original four Python lanes, protected `pypi` environment, configured Trusted Publisher, explicit enable variable and first-project vacancy. The successful publishing run built and independently installed the wheel/sdist, created the selected tag, uploaded with OIDC, created the GitHub Release after upload and disabled the publisher. The earlier first-project activation procedure is historical; do not execute it. Subsequent main merges were permanently ineligible under that historical implementation. The subsequent normal publisher is separately authorised to initiate after eligible current-main quality; historical first-project gates remain retired.

The approved identity was PyRORB / Chain-Frost / pyrorb / publish.yml / pypi. The historical protected environment required the sole owner reviewer and exactly the main branch. The normal replacement reuses this identity, not the first-project trigger. The historical reviewer requirement is superseded for future routine releases by the owner-approved unattended policy. The original preparation and workflow history remain available in #215/#220 and the dated work records.

## Authoritative references

- [PyPI: using a Trusted Publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/) describes OIDC, environment matching and job-scoped `id-token: write`.
- [PyPI: creating a project through OIDC](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) describes pending publishers and first publication.
- [PyPA publishing action](https://github.com/pypa/gh-action-pypi-publish) documents separate build/upload jobs, Linux support and artifact publishing.
- [GitHub: `workflow_run`](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run) documents completion events, default-branch identity and privileged-trigger risks. [Manual dispatch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch) remains an optional guarded entry point.
- [GitHub: secure use](https://docs.github.com/en/actions/reference/security/secure-use) describes least privilege, pinned action revisions and safe handling of workflow inputs.
- [Setuptools: direct URL dependencies](https://setuptools.pypa.io/en/latest/userguide/dependency_management.html#direct-url-dependencies) explains why direct Git/archive requirements are excluded from uploaded metadata.


The environment and deployment-branch-policy REST reads require only the existing
job-scoped `actions: read` permission; no administration permission is requested.
See GitHub's [environment endpoint](https://docs.github.com/en/rest/deployments/environments#get-an-environment)
and [deployment policy endpoint](https://docs.github.com/en/rest/deployments/branch-policies#list-deployment-branch-policies).
A protected-branches-only policy is insufficient because it can include branches
other than `main`. API failures or incomplete policy inventories block release.
