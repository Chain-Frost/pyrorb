"""Exclusive creation of report sets, with best-effort rollback on failure."""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path


def write_new_files(files: Iterable[tuple[Path, str | bytes]]) -> tuple[Path, ...]:
    """Write each payload once. Only paths successfully opened here enter rollback.

    Callers own directory creation and domain-specific preflight diagnostics.
    Individual exclusive opens also protect against collisions after preflight.
    """
    created: list[tuple[Path, os.stat_result]] = []
    try:
        for path, content in files:
            payload = content.encode("utf-8") if isinstance(content, str) else content
            with path.open("xb") as stream:
                created.append((path, os.fstat(stream.fileno())))
                stream.write(payload)
        return tuple(path for path, _ in created)
    except BaseException as error:
        for path, identity in reversed(created):
            try:
                if os.path.samestat(identity, path.lstat()):
                    path.unlink()
            except FileNotFoundError:
                continue
            except OSError as cleanup:
                error.add_note(f"Could not remove {path}: {cleanup}")
        raise


def write_new_directory(directory: Path, files: Iterable[tuple[Path, bytes]]) -> tuple[Path, ...]:
    """Create a directory for a new set, preserving any unrelated contents on failure."""
    directory.mkdir()
    try:
        return write_new_files(files)
    except BaseException as error:
        try:
            directory.rmdir()
        except OSError as cleanup:
            error.add_note(f"Could not remove {directory}: {cleanup}")
        raise
