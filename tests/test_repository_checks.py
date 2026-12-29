"""Exercise the extracted Markdown-link checker without any model execution."""

import runpy
from collections.abc import Callable
from pathlib import Path
from typing import cast

CHECKS = runpy.run_path(str(Path(__file__).absolute().parents[1] / "repo-scripts" / "check_repository.py"))
MARKDOWN_ERRORS = cast("Callable[[Path, str], list[str]]", CHECKS["markdown_errors"])


def test_local_markdown_links_and_anchors(tmp_path: Path) -> None:
    document = tmp_path / "README.md"
    (tmp_path / "local guide.md").write_text("# Local guide\n", encoding="utf-8")
    document.write_text("[Guide](local%20guide.md#local-guide) [Here](#local)\n", encoding="utf-8")
    assert MARKDOWN_ERRORS(document, "README.md") == []


def test_missing_link_is_reported(tmp_path: Path) -> None:
    document = tmp_path / "README.md"
    document.write_text("[Missing](missing.md)\n", encoding="utf-8")
    assert MARKDOWN_ERRORS(document, "README.md") == ["Broken relative link in README.md: missing.md"]


def test_external_links_are_not_fetched(tmp_path: Path) -> None:
    document = tmp_path / "README.md"
    document.write_text("[Site](https://example.invalid/) [Mail](mailto:review@example.invalid)\n", encoding="utf-8")
    assert MARKDOWN_ERRORS(document, "README.md") == []


def test_only_explicitly_approved_workflows_are_allowed() -> None:
    assert CHECKS["ALLOWED_WORKFLOWS"] == {".github/workflows/quality.yml", ".github/workflows/publish.yml"}


def test_evidence_discovery_and_original_source_integrity(tmp_path: Path) -> None:
    evidence_errors = cast("Callable[[Path, list[str]], list[str]]", CHECKS["evidence_errors"])
    work = tmp_path / "docs/work"
    work.mkdir(parents=True)
    assert evidence_errors(tmp_path, [])
    register = work / "RECORD_REVIEW.md"
    original = (Path(__file__).absolute().parents[1] / "docs/work/RECORD_REVIEW.md").read_text(encoding="utf-8")
    register.write_text(original, encoding="utf-8")
    index = work / "README.md"
    index.write_text("", encoding="utf-8")
    paths = ["docs/work/2026-12-31-case.md", "docs/validation/report.md"]
    assert evidence_errors(tmp_path, paths) == [
        "Unindexed work record: docs/work/2026-12-31-case.md",
        "Unindexed validation report: docs/validation/report.md",
    ]
    index.write_text("[Case](2026-12-31-case.md) [Report](../validation/report.md#results)", encoding="utf-8")
    assert not evidence_errors(tmp_path, paths)
    source = next(line for line in original.splitlines() if line.startswith("- [20"))
    for changed in (
        original.replace(source, ""),
        original + source,
        original.replace(source, source.replace("0803f232", "deadbeef")),
    ):
        register.write_text(changed, encoding="utf-8")
        assert evidence_errors(tmp_path, paths)
