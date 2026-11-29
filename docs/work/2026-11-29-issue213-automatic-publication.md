# Issue #213 — automatic protected software publication

Owner requested automatic release initiation after successful main quality,
following ryan-tools' release approach. The previous manual-only publisher
(#254) was merged at `0053b757b15c39a98792e0fdd8391db4080f7dba`. This change retains its
same filename, protected environment, publisher identity and artifact gates.
Manual dispatch remains an optional guarded entry point; no new workflow,
account registration, secret or version input. This is not final scientific
acceptance and does not alter the numerical or native scope.

The read-only eligibility job accepts only successful same-repository
Windows quality push completions for the actual default-branch/current-main
source and a single matching merged PR. It uses the completion run ID in the
existing REST-backed exact quality selector, and requires the two main Python
lanes plus aggregate. The manual path performs the same checks with a selected
exact-main successful run. PR label `skip-release` or merge commit
`[skip release]` skips before build, with rechecks before tagging and upload.
A pre-existing calendar tag for the source stops duplicate allocation; inspect
any reserved-but-unpublished tag before separately authorised recovery. No
backfill, no rerun upload, no untrusted CI artifacts or source checkout in the
OIDC job. Source advance blocks publication.

Verified against current [GitHub workflow-run documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run)
and [PyPI trusted publisher security guidance](https://docs.pypi.org/trusted-publishers/security-model/).
The exact inline eligibility function passed 24 mocked GitHub API cases
(successful automatic/manual, failed/cancelled/wrong CI, forks and stale heads,
direct/unmerged or ambiguous PRs, opt-outs, duplicate tags and malformed run ID).
These are mocked selection checks, not a hosted workflow run. Static regression
tests cover trigger/permission/guard wiring; the release build additionally runs
the direct-depth STM suite in both isolated distribution environments.
Full local checkout failed GitHub DNS; Ruff, Pyright and actionlint are not
installed locally. Existing hosted PR quality and independent review are
required. No new tag, upload, setting or workflow enablement occurred.

After review and owner-approved merge, enable the updated workflow if still
disabled, then allow eligible successful main CI to initiate publication.
Manual dispatch under identical gates may initialise if the first completion
was missed while disabled. Inspect the build receipts and approve the existing
protected deployment. Do not bypass the approval or change the historical
one-shot trigger. After verified publication continue ryan-tools #346.

## Subsequent owner decision — unattended routine publication

The owner authorised removal of mandatory deployment approval for future routine
releases. The v26.11.29.1 run (46240016700) succeeded with the prior protected
policy. Concurrent #259 merged at `4911c83d7ee23d9dffadd39b66ca0889fa20073b`;
its main quality is in progress. The policy PR changes both environment guards to
require no required-reviewer rule, retains the same explicit main-only branch
policy and disabled administrator bypass, and retains every source/CI/tag/artifact/
OIDC guard. The workflow and existing policy tests are changed together. The exact
jq predicates passed 14 local positive/negative controls, including an old reviewer
rule, missing or null rules, enabled/missing bypass flag, incorrect or missing
branch policy, and extra/wildcard/tag branches. This is not a live environment
check, full repository run or deployment. Finish any in-flight publication before
merging this change and removing Required reviewers in the existing environment.
Verify main-only branch restriction and disabled administrator bypass. Use the
skip-release opt-out for a policy-only merge if #259 is already published; otherwise
coordinate the eligible current-main release and settings transition before build.
See [Publishing](../PUBLISHING.md).
