"""Run inexpensive local quality gates without launching reference engines."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[1]
MINIMUM_PYTHON = (3, 11)  # Match the supported Python version floor.
# Keep style checks and example collection on reviewed first-party modules.
DOCUMENTED = (
    "src/pyrorb/arr_losses.py",
    "src/pyrorb/arr_storm.py",
    "src/pyrorb/calibration.py",
    "src/pyrorb/reach_routing.py",
    "src/pyrorb/single_storm.py",
)
COMMANDS: tuple[tuple[str, ...], ...] = (
    ("repo-scripts/check_repository.py",),
    ("repo-scripts/sync_pyromb_writer.py",),
    ("-m", "ruff", "check", "--no-fix", "."),
    ("-m", "ruff", "check", "--select", "D", *DOCUMENTED),
    ("-m", "ruff", "format", "--check", "."),
    ("-m", "pyright", "--pythonpath", sys.executable),
    ("-m", "pytest", "--doctest-modules", *DOCUMENTED),
    ("-m", "pytest", "--durations=20", "-m", "not native and not benchmark"),
)


def main() -> int:
    if sys.version_info[:2] < MINIMUM_PYTHON:
        print("Python 3.11 or newer is required for this check suite.", file=sys.stderr)
        return 2
    for arguments in COMMANDS:
        print(f"Checking: {sys.executable} {' '.join(arguments)}", flush=True)
        # Only the current interpreter and the fixed command table are executed; no shell.
        result = subprocess.run(  # noqa: S603 -- reviewed fixed commands, no external command text
            [sys.executable, *arguments], cwd=ROOT, check=False
        )
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
