"""Offline check of the reviewed Ryan Core sources documented in docs/third_party/RYAN_CORE.md."""

from hashlib import sha256
from pathlib import Path

from pyrorb._vendor import ryan_core


def test_ryan_core_snapshot() -> None:
    root = Path(ryan_core.__file__).parent
    expected = {
        "_midpoint.py": "ea727aacce3d00f796cf43be83bb244655dbe99ba90e19ef24b3fd5720f2c3b2",
        "file_verification.py": "be34585d56d6b286d73839e30216e01edb499bb13bbcc0f7ad6d1ff019307913",
        "numeric_validation.py": "6fa697670768e27e6c10098529851fa7176c61388e573a682b9f172a519ca602",
    }
    assert {
        path.name: sha256(path.read_bytes()).hexdigest() for path in root.glob("*.py") if path.name != "__init__.py"
    } == expected
