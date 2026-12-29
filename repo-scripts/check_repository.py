"""Check tracked/candidate files and relative Markdown links; never run native models."""

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).absolute().parents[1]
FORBIDDEN_SUFFIXES = {".exe", ".dll", ".whl", ".pyc", ".pdf"}
ALLOWED_WORKFLOWS = {".github/workflows/quality.yml", ".github/workflows/publish.yml"}
LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def markdown_errors(path: Path, name: str) -> list[str]:
    """Return missing local link targets without fetching external URLs."""
    errors: list[str] = []
    for target in LINK.findall(path.read_text(encoding="utf-8")):
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
            continue
        relative = unquote(target.split("#", 1)[0])
        if relative and not (path.parent / relative).exists():
            errors.append(f"Broken relative link in {name}: {target}")
    return errors


def evidence_errors(root: Path, paths: list[str]) -> list[str]:
    """Check discoverability and the frozen source set even in a shallow checkout."""
    index = root / "docs/work/README.md"
    register = root / "docs/work/RECORD_REVIEW.md"
    if not index.is_file() or not register.is_file():
        return ["Missing work index or validation source register"]
    targets = {link.partition("#")[0] for link in LINK.findall(index.read_text(encoding="utf-8"))}
    errors: list[str] = []
    for name in paths:
        if re.fullmatch(r"docs/work/\d{4}-\d{2}-\d{2}-.+\.md", name) and Path(name).name not in targets:
            errors.append(f"Unindexed work record: {name}")
        if name.startswith("docs/validation/") and name.endswith(".md") and f"../{name[5:]}" not in targets:
            errors.append(f"Unindexed validation report: {name}")

    # Compare filenames against the original Git tree, independent of report grouping.
    prefix = "https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/"
    sources = sorted(
        link.removeprefix(prefix)
        for link in LINK.findall(register.read_text(encoding="utf-8"))
        if link.startswith(prefix) and link.removeprefix(prefix).startswith("20")
    )
    digest = hashlib.sha256("\n".join(sources).encode()).hexdigest()
    if digest != "a1ed76054c836b048cae5b4ae386c9b9db615f6fa0bd59a655f2d37511ada9b7":
        errors.append("Expected each of the 258 original work records exactly once at 0803f232 in RECORD_REVIEW.md")
    return errors


def main() -> int:
    git_executable = shutil.which("git")
    if git_executable is None:
        print("Git is required for repository checks.", file=sys.stderr)
        return 2
    # Resolve the executable once, pass fixed Git arguments, and never invoke a shell.
    result = subprocess.run(  # noqa: S603 -- resolved Git executable with fixed read-only arguments
        [git_executable, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    paths = sorted(set(result.stdout.decode("utf-8").split("\0")) - {""})
    errors = evidence_errors(ROOT, [name for name in paths if (ROOT / name).is_file()])
    for name in paths:
        path = ROOT / name
        if name.startswith((".local/", "results/", "reports/", "dist/", "build/")) or (
            name.startswith(".github/workflows/") and name not in ALLOWED_WORKFLOWS
        ):
            errors.append(f"Disallowed tracked/candidate path: {name}")
        if path.suffix.lower() in FORBIDDEN_SUFFIXES:
            errors.append(f"Reference/binary artifact must remain outside Git: {name}")
        if not path.is_file():
            continue
        if path.stat().st_size > 1_000_000:
            errors.append(f"File exceeds the 1 MB bootstrap review limit: {name}")
        if path.suffix.lower() == ".md":
            errors.extend(markdown_errors(path, name))
    for error in errors:
        print(error, file=sys.stderr)
    print(f"Repository checks: {len(paths)} files, {len(errors)} errors.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
