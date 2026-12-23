"""Exclusive creation of output sets, with best-effort rollback on failure."""

from __future__ import annotations

import os
import stat
from collections.abc import Callable, Generator, Iterable
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import BinaryIO, Self, TextIO, TypeVar

_Stream = TypeVar("_Stream", BinaryIO, TextIO)


@dataclass(slots=True)
class _Created:
    path: Path
    identity: os.stat_result
    completed: bool = False
    writer_end: int | None = None

    def extended(self, current: os.stat_result) -> bool:
        return self.writer_end is not None and current.st_size > self.writer_end

    def remove_if_unchanged(self) -> None:
        current = self.path.lstat()
        if not os.path.samestat(self.identity, current) or self.extended(current):
            return
        if stat.S_ISDIR(self.identity.st_mode):
            self.path.rmdir()
        elif not self.completed or (
            current.st_size == self.identity.st_size and current.st_mtime_ns == self.identity.st_mtime_ns
        ):
            self.path.unlink()


class NewFiles:
    """Own newly created files and directories until the caller finishes verification.

    Write sequentially to one stream at a time. Detect replacement and external
    extension where possible. In-place edits during an open write can remain
    indistinguishable from bytes produced by the writer. Cleanup
    on exception cannot provide atomic publication or survive process loss.
    Appendable execution checkpoints have separate recovery semantics.
    """

    def __init__(self) -> None:
        self._created: list[_Created] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, _kind: type[BaseException] | None, error: BaseException | None, _traceback: TracebackType | None
    ) -> None:
        if error is not None:
            for entry in reversed(self._created):
                try:
                    entry.remove_if_unchanged()
                except FileNotFoundError:
                    continue
                except OSError as cleanup:
                    error.add_note(f"Could not remove {entry.path}: {cleanup}")
        self._created.clear()

    def mkdir(self, directory: Path) -> None:
        """Only remove a directory created here, and only if it is still empty."""
        directory.mkdir()
        self._created.append(_Created(directory, directory.lstat()))

    @contextmanager
    def _opened(self, path: Path, open_stream: Callable[[], _Stream]) -> Generator[_Stream, None, None]:
        stream = open_stream()
        try:
            entry = _Created(path, os.fstat(stream.fileno()))
            self._created.append(entry)
            try:
                yield stream
            finally:
                # Capture our position before close, even on a producer error. An
                # unavailable position must not mask the original write exception.
                with suppress(AttributeError, OSError, ValueError):
                    entry.writer_end = stream.tell()
        except BaseException as error:
            try:
                stream.close()
            except OSError as cleanup:
                error.add_note(f"Could not close {path}: {cleanup}")
            raise
        else:
            stream.close()
            final = path.lstat()
            if not os.path.samestat(entry.identity, final):
                message = f"Output replaced during write: {path}"
                raise OSError(message)
            if entry.extended(final):
                message = f"Output extended by another writer: {path}"
                raise OSError(message)
            entry.identity = final
            entry.completed = True

    def binary(self, path: Path) -> AbstractContextManager[BinaryIO]:
        return self._opened(path, lambda: path.open("xb"))

    def text(self, path: Path) -> AbstractContextManager[TextIO]:
        return self._opened(path, lambda: path.open("x", encoding="utf-8", newline=""))

    def write(self, path: Path, content: str | bytes) -> None:
        payload = content.encode("utf-8") if isinstance(content, str) else content
        with self.binary(path) as stream:
            if stream.write(payload) != len(payload):
                message = f"Incomplete output write: {path}"
                raise OSError(message)

    def write_all(self, files: Iterable[tuple[Path, str | bytes]]) -> tuple[Path, ...]:
        paths: list[Path] = []
        for path, content in files:
            self.write(path, content)
            paths.append(path)
        return tuple(paths)


def write_new_file(path: Path, content: str | bytes) -> None:
    """Write one payload exclusively and roll back a failed write or close."""
    with NewFiles() as outputs:
        outputs.write(path, content)


def write_new_files(files: Iterable[tuple[Path, str | bytes]]) -> tuple[Path, ...]:
    """Write each payload once. Callers own directory creation and preflight diagnostics."""
    with NewFiles() as outputs:
        return outputs.write_all(files)


def write_new_directory(directory: Path, files: Iterable[tuple[Path, bytes]]) -> tuple[Path, ...]:
    """Create a directory for a new set, preserving any unrelated contents on failure."""
    with NewFiles() as outputs:
        outputs.mkdir(directory)
        return outputs.write_all(files)
