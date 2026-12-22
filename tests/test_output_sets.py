"""Common report writers must leave no incomplete set after a failed write."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pyrorb._output import write_new_directory, write_new_files
from pyrorb.arr_result_summary import DeterministicSummary, write_summary


@pytest.mark.parametrize("failure", ["collision", "duplicate", "encoding"])
def test_rollback(tmp_path: Path, failure: str) -> None:
    first = tmp_path / "first"
    existing = tmp_path / "existing"
    existing.write_bytes(b"original")
    target = {"collision": existing, "duplicate": first, "encoding": tmp_path / "new"}[failure]
    with pytest.raises(UnicodeEncodeError if failure == "encoding" else FileExistsError):
        write_new_files([(first, "ok"), (target, "\ud800" if failure == "encoding" else b"new")])
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == b"original"


class _InvalidSummary(DeterministicSummary):
    def to_csv(self) -> str:
        return "\ud800"

    def to_text(self) -> str:
        return "ok"


def test_summary_encoding_failure(tmp_path: Path) -> None:
    summary = _InvalidSummary({})
    with pytest.raises(UnicodeEncodeError):
        write_summary(tmp_path / "summary", summary)
    assert not list(tmp_path.iterdir())


def test_directory_rollback(tmp_path: Path) -> None:
    directory = tmp_path / "reports"
    path = directory / "duplicate"
    with pytest.raises(FileExistsError):
        write_new_directory(directory, [(path, b"a"), (path, b"b")])
    assert not directory.exists()


def test_rollback_preserves_replacement(tmp_path: Path) -> None:
    first = tmp_path / "first"
    replacement = tmp_path / "replacement"

    def files() -> Iterator[tuple[Path, str]]:
        yield first, "report"
        replacement.write_text("unrelated", encoding="utf-8")
        replacement.replace(first)
        yield tmp_path / "second", "\ud800"

    with pytest.raises(UnicodeEncodeError):
        write_new_files(files())
    assert first.read_text(encoding="utf-8") == "unrelated"
