"""Common report writers must leave no incomplete set after a failed write."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pyrorb._output import NewFiles, write_new_directory, write_new_files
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


@pytest.mark.parametrize("failure", ["write", "close", "short"])
def test_failed_stream_closes_and_rolls_back_without_masking_first_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    path = tmp_path / "output"
    original = Path.open

    class BrokenOutput:
        def __init__(self, destination: Path, mode: str) -> None:
            assert mode == "xb"
            self.stream = original(destination, "xb")

        def fileno(self) -> int:
            return self.stream.fileno()

        def write(self, content: bytes) -> int:
            if failure == "write":
                message = "failed write"
                raise OSError(message)
            return self.stream.write(content[:-1] if failure == "short" else content)

        def close(self) -> None:
            self.stream.close()
            if failure != "short":
                message = "failed close"
                raise OSError(message)

    def broken_open(destination: Path, mode: str) -> BrokenOutput:
        return BrokenOutput(destination, mode)

    expected = "Incomplete output write" if failure == "short" else f"failed {failure}"
    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", broken_open)
        with pytest.raises(OSError, match=expected) as caught:
            write_new_files([(path, b"report")])
    if failure == "write":
        assert "failed close" in caught.value.__notes__[0]
    assert not path.exists()
    assert write_new_files([(path, b"report")]) == (path,)


def test_rollback_preserves_external_edits(tmp_path: Path) -> None:
    first = tmp_path / "first"

    def files() -> Iterator[tuple[Path, str]]:
        yield first, "report"
        first.write_text("externally edited", encoding="utf-8")
        message = "reader failed"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError, match="reader failed"):
        write_new_files(files())
    assert first.read_text(encoding="utf-8") == "externally edited"


@pytest.mark.parametrize("failed", [True, False])
def test_rollback_preserves_concurrent_append_while_stream_open(tmp_path: Path, *, failed: bool) -> None:
    path = tmp_path / "report"
    expected = RuntimeError if failed else OSError

    def write_output() -> None:
        with NewFiles() as outputs, outputs.binary(path) as stream:
            stream.write(b"partial")
            stream.flush()
            with path.open("ab") as other:
                other.write(b" external data")
            if failed:
                message = "generator failure"
                raise RuntimeError(message)

    with pytest.raises(expected, match="generator failure" if failed else "Output extended"):
        write_output()
    assert path.read_bytes() == b"partial external data"


def test_rollback_removes_buffered_partial_stream(tmp_path: Path) -> None:
    path = tmp_path / "report"

    def write_output() -> None:
        with NewFiles() as outputs, outputs.text(path) as stream:
            stream.write("partial é")
            message = "generator failure"
            raise RuntimeError(message)

    with pytest.raises(RuntimeError, match="generator failure"):
        write_output()
    assert not path.exists()
