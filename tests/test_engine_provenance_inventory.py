"""Synthetic controls for a two-package implementation and compatibility inventory."""

from __future__ import annotations

import hashlib
from pathlib import Path
from zipfile import ZipFile

import pytest

from runoff_routing import engine_provenance
from runoff_routing.engine_provenance import identify_implementation, verify_installed_wheel


@pytest.fixture
def dual_package_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    sources = {
        "pyrorb/__init__.py": b'"""Canonical package."""\n',
        "pyrorb/engine_provenance.py": b"# canonical source\n",
        "pyrorb/rorb_readers/reader_types.py": b"# canonical reader\n",
        "pyrorb/py.typed": b"",
        "runoff_routing/__init__.py": b'"""Compatibility package."""\n',
        "runoff_routing/rorb_readers/reader_types.py": b"# compatibility shim\n",
        "runoff_routing/py.typed": b"",
    }
    for name, contents in sources.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
    monkeypatch.setattr(engine_provenance, "__file__", str(tmp_path / "pyrorb" / "engine_provenance.py"))
    monkeypatch.setattr(engine_provenance, "_PACKAGE_SOURCE_NAMES", ("pyrorb", "runoff_routing"))
    return sources


def _wheel(root: Path, sources: dict[str, bytes]) -> Path:
    wheel = root / "pyrorb-0.0.0.dev0-py3-none-any.whl"
    with ZipFile(wheel, mode="w") as archive:
        for name, contents in sources.items():
            archive.writestr(name, contents)
    return wheel


def test_dual_package_sources_are_bound_to_wheel_and_fingerprint(
    tmp_path: Path, dual_package_sources: dict[str, bytes]
) -> None:
    wheel = _wheel(tmp_path, dual_package_sources)
    assert verify_installed_wheel(wheel) == hashlib.sha256(wheel.read_bytes()).hexdigest()
    original = identify_implementation.__wrapped__()
    shim = tmp_path / "runoff_routing" / "rorb_readers" / "reader_types.py"
    shim.write_bytes(b"# changed compatibility shim\n")
    assert identify_implementation.__wrapped__().revision != original.revision
    with pytest.raises(ValueError, match="Wheel package source bytes disagree"):
        verify_installed_wheel(wheel)


@pytest.mark.parametrize("name", ["pyrorb/__init__.py", "runoff_routing/py.typed"])
def test_dual_package_wheel_refuses_omitted_source(
    tmp_path: Path, dual_package_sources: dict[str, bytes], name: str
) -> None:
    del dual_package_sources[name]
    with pytest.raises(ValueError, match="Wheel package source file inventory differs"):
        verify_installed_wheel(_wheel(tmp_path, dual_package_sources))


def test_dual_package_wheel_refuses_unreviewed_compatibility_member(
    tmp_path: Path, dual_package_sources: dict[str, bytes]
) -> None:
    dual_package_sources["runoff_routing/extra.dat"] = b"unreviewed"
    with pytest.raises(ValueError, match="duplicate or unreviewed package source entries"):
        verify_installed_wheel(_wheel(tmp_path, dual_package_sources))


@pytest.mark.parametrize("name", ["pyrorb", "runoff_routing"])
def test_dual_package_inventory_requires_each_package_root(
    tmp_path: Path, dual_package_sources: dict[str, bytes], name: str
) -> None:
    wheel = _wheel(tmp_path, dual_package_sources)
    (tmp_path / name / "__init__.py").unlink()
    with pytest.raises(ValueError, match=f"Cannot identify the installed {name} package"):
        verify_installed_wheel(wheel)


def test_fingerprint_distinguishes_single_and_dual_package_inventory(
    dual_package_sources: dict[str, bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    # These are manufactured inventories, not historical runtime identities.
    assert "runoff_routing/__init__.py" in dual_package_sources
    migrated = identify_implementation.__wrapped__().revision
    monkeypatch.setattr(engine_provenance, "_PACKAGE_SOURCE_NAMES", ("runoff_routing",))
    assert identify_implementation.__wrapped__().revision != migrated
