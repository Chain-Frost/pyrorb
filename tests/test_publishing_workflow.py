"""Protect the selected-release workflow and the retired first-project preflight."""

import re
from pathlib import Path

WORKFLOW = Path(__file__).absolute().parents[1] / ".github" / "workflows" / "publish.yml"


def test_publisher_requires_current_main_and_successful_quality() -> None:
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in source
    assert "workflow_run:" in source
    assert "workflows: [Windows quality]" in source
    assert "types: [completed]" in source
    assert "branches: [main]" in source
    assert "github.event.workflow_run.head_sha == github.sha" in source
    assert "github.event.workflow_run.event == 'push'" in source
    assert "github.event.workflow_run.conclusion == 'success'" in source
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in source
    assert "needs.eligibility.outputs.eligible == 'true'" in source
    assert '($trigger == "" or (.id | tostring) == $trigger)' in source
    assert "\n  push:" not in source
    assert "\n  pull_request:" not in source
    assert "PYPI_ONE_SHOT_ENABLED" not in source
    assert "PYPI_PUBLISH_ENABLED" not in source
    assert "inputs." not in source
    assert "github.event_name == 'workflow_dispatch'" in source
    assert "github.ref == 'refs/heads/main'" in source
    assert "github.run_attempt == 1" in source
    assert ".head_sha == $sha" in source
    assert '.event == "push"' in source
    assert '.path == ".github/workflows/quality.yml"' in source
    assert "windows-python-versions (3.11)" in source
    assert "windows-python-versions (3.14)" in source
    assert "windows-python-313" in source
    assert 'ZoneInfo("Australia/Perth")' in source
    assert "auto_release_version.py next" in source
    assert "auto_release_version.py stamp" in source


def test_release_skips_unmerged_opted_out_or_already_tagged_sources() -> None:
    source = WORKFLOW.read_text(encoding="utf-8")
    eligibility, rest = source.split("\n  build:\n", 1)
    assert "listPullRequestsAssociatedWithCommit" in eligibility
    assert "pr.merge_commit_sha === sha" in eligibility
    assert 'pr.base.ref === "main"' in eligibility
    assert "main.object.sha !== sha" in eligibility
    assert "merges.length !== 1" in eligibility
    assert "skip-release" in eligibility
    assert r"\[skip release\]" in eligibility
    assert "existing.length === 1" in eligibility
    assert "listTags" in eligibility
    assert "createRef" not in eligibility
    assert "id-token:" not in eligibility
    assert "contents: write" not in eligibility
    _, tag_and_publish = rest.split("\n  tag:\n", 1)
    tag, after_tag = tag_and_publish.split("\n  publish:\n", 1)
    publish, _ = after_tag.split("\n  release:\n", 1)
    assert "skip-release" in tag
    assert "listTags" in tag
    assert 'index("skip-release") == null' in publish
    assert "merge_commit_sha == $sha" in publish


def test_publisher_permissions_and_protected_upload() -> None:
    source = WORKFLOW.read_text(encoding="utf-8")
    build, after_build = source.split("\n  tag:\n", 1)
    tag, after_tag = after_build.split("\n  publish:\n", 1)
    publish, release = after_tag.split("\n  release:\n", 1)
    assert source.count("id-token: write") == 1
    assert "id-token: write" in publish
    assert "environment:\n      name: pypi" in publish
    assert "actions/checkout@" not in publish
    assert "pip install" not in publish
    assert "contents: write" not in build
    assert "contents: write" not in publish
    assert "contents: write" in tag
    assert "contents: write" in release
    assert "actions: write" not in source
    assert "digest-mismatch: error" in publish
    assert "skip-existing: 'false'" in publish
    assert "needs: [build, tag]" in publish
    assert "createRef" in tag
    assert "createRelease" not in tag
    assert "createRelease" in release
    assert "needs: [build, publish]" in release
    assert "needs.publish.result == 'success'" in release
    assert "calendar_parts(version) <= calendar_parts(released)" in publish


def test_missing_unprotected_environment_blocks_publication() -> None:
    source = WORKFLOW.read_text(encoding="utf-8")
    assert source.count("environments/pypi") == 4
    assert source.count('(.protection_rules | type == "array")') == 2
    assert source.count('select(.type == "required_reviewers")] | length) == 0') == 2
    assert "reviewer.login" not in source
    assert source.count(".can_admins_bypass == false") == 2
    assert source.count("deployment_branch_policy.custom_branch_policies == true") == 2
    assert source.count("deployment_branch_policy.protected_branches == false") == 2
    assert source.count("deployment-branch-policies?per_page=100") == 2
    assert source.count(".total_count == 1") == 2
    assert source.count("(.branch_policies | length) == 1") == 2
    assert source.count('.branch_policies[0].name == "main"') == 2
    assert source.count('.branch_policies[0].type == "branch"') == 2
    assert source.count("actions: read") == 2


def test_release_checks_exact_artifacts_and_installed_apis() -> None:
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "check_release.py --tag=" in source
    assert "twine check --strict" in source
    assert "-m pip install -e '.[dev]'" in source
    assert 'pip install "${files[0]}"' in source
    assert 'pip install "${files[0]}[mcp,dev,research]"' in source
    assert "requirements-catg.txt" not in source
    assert 'pytest --import-mode=importlib "$GITHUB_WORKSPACE/tests/test_rorb_ge_authoring.py"' in source
    assert "find_spec('pyromb') is None" in source
    assert "assert parse_catg(serialize_catg(model)).model == model" in source
    assert "from pyrorb.rorb_readers.output_reader import bind_output_site_columns" in source
    assert "pyrorb.tuflow_rainfall --help" in source
    assert "from ryan_library" not in source
    assert "verify_installed_wheel" in source
    assert 'pytest --import-mode=importlib "$GITHUB_WORKSPACE/tests/test_rorb_direct_stm.py"' in source
    assert "cmp " in source


def test_all_actions_expressions_are_closed() -> None:
    """Reject unclosed and surplus braces in privileged workflow expressions."""
    expression = re.compile(r"\$\{\{[^{}]+\}\}")
    for line in WORKFLOW.read_text(encoding="utf-8").splitlines():
        if "${{" not in line:
            continue
        without_expressions = expression.sub("", line)
        assert "${{" not in without_expressions, f"Unclosed GitHub expression: {line}"
        assert "{" not in without_expressions, f"Stray GitHub expression brace: {line}"
        assert "}" not in without_expressions, f"Stray GitHub expression brace: {line}"


def test_quality_requires_every_matrix_lane_and_has_no_publication_permissions() -> None:
    quality = WORKFLOW.with_name("quality.yml").read_text(encoding="utf-8")
    assert "github.event.pull_request.number == 220" not in quality
    assert "release-configuration" not in quality
    assert "PYPI_ONE_SHOT_ENABLED" not in quality
    assert "id-token:" not in quality
    assert "actions: write" not in quality
    assert "contents: write" not in quality
    assert "environment:" not in quality
    assert """github.event_name == 'pull_request' && '["3.11"]' || '["3.11","3.14"]'""" in quality
    assert "tests/installed_wheel.py" in quality
    assert 'python -m pytest -q --import-mode=importlib "$wheelSmoke"' in quality
    assert "Source and installed-wheel CMD reports differ" in quality
    aggregate = quality.split("  windows-python-313:\n", 1)[1]
    assert "needs: windows-python-versions" in aggregate
    assert "if: ${{ always() }}" in aggregate
    assert "MATRIX_RESULT: ${{ needs.windows-python-versions.result }}" in aggregate
    assert "if ($env:MATRIX_RESULT -ne 'success') {" in aggregate
    assert "throw 'All Python compatibility quality lanes must pass.'" in aggregate
