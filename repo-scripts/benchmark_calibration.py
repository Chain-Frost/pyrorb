"""Time complete fixed-loss searches on one of two public software controls."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from pyrorb.calibration import MAX_TRIALS, Target, Trial, search
from pyrorb.cmd_engine import CmdImplementation, cmd_implementation_identity
from pyrorb.engine_provenance import identify_implementation
from pyrorb.project_json import EmbeddedRun, Project, import_rorb_project, write_project
from pyrorb.rorb_model import RunModel, from_json

ROOT = Path(__file__).resolve().parents[1]


def _load_case(project: Path, *, original: bool) -> None:
    if not original:
        run = from_json((ROOT / "examples/synthetic-run.json").read_text(encoding="utf-8"))
        if not isinstance(run, RunModel):
            message = "Expected complete example model"
            raise ValueError(message)
        write_project(project, Project("synthetic", "explicit", EmbeddedRun(run)))
        return
    root = ROOT / "tests/fixtures/regression-v1"
    register = json.loads((root / "register.json").read_text(encoding="utf-8"))
    case = next(item for item in register["cases"] if item["case_id"] == "review-design-baseline")
    inputs: dict[str, Path] = {}
    for source in case["files"]:
        path = root / source["path"]
        if path.suffix in {".par", ".catg", ".stm"}:
            if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
                message = f"Fixture drift at {path}"
                raise ValueError(message)
            inputs[path.suffix] = path
    saved = import_rorb_project(
        project,
        identifier="portable_cmd",
        rainfall_profile="legacy-rorb",
        parameters=inputs[".par"],
        catchment=inputs[".catg"],
        storm=inputs[".stm"],
    )
    write_project(project, saved)


def measure(project: Path, trials: tuple[Trial, ...], workers: int, implementation: CmdImplementation) -> int:
    target = Target("storm", "print_1", peak_m3_s=10)
    started = time.perf_counter()
    report = search(project, target, trials, budget=len(trials), workers=workers, cmd_implementation=implementation)
    elapsed = time.perf_counter() - started
    counts = Counter(row.status for row in report.results)
    digest = hashlib.sha256(repr(report.results).encode()).hexdigest()
    print(
        json.dumps(
            {
                "project": report.project_id,
                "model_sha256": report.base_model_sha256,
                "python": platform.python_version(),
                "implementation": identify_implementation().revision,
                "workers_requested": workers,
                "backend": implementation,
                **cmd_implementation_identity(implementation),
                "trials": len(trials),
                "elapsed_s": elapsed,
                "trials_per_second": len(trials) / elapsed,
                "statuses": counts,
                "ordered_repr_sha256": digest,
            },
            allow_nan=False,
        ),
        flush=True,
    )
    return int(counts["computed_unvalidated"] != len(trials))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", action="store_true")
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--cmd-implementation", choices=("reference", "numba"), default="reference")
    parser.add_argument("--warmup", action="store_true", help="report one additional serial trial before timing")
    args = parser.parse_args()
    if not 1 <= args.count <= MAX_TRIALS:
        parser.error(f"Expected 1 to {MAX_TRIALS} trials")
    trials = tuple(
        Trial(10 + (i // 1000) * 0.01, 20 + (i // 10) % 100 / 10, 4 + (i % 10) / 10, 0.8)
        if args.original
        else Trial(0.5 + (i // 1000) * 0.01, (i // 10) % 100 / 10, (i % 10) / 10, 1)
        for i in range(args.count)
    )
    with TemporaryDirectory() as directory:
        project = Path(directory) / "project.json"
        _load_case(project, original=args.original)
        if args.warmup and measure(project, trials[:1], 1, args.cmd_implementation):
            return 1
        return measure(project, trials, args.workers, args.cmd_implementation)


if __name__ == "__main__":
    raise SystemExit(main())
