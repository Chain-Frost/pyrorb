"""Opt-in saved-plan preparation timing, reusing the existing #265 benchmark recipe.

Run each trial in a fresh process with the intended source or installed wheel.
The frozen 256-event cohort uses all preburst variants; larger cohorts change
only the allocation count and use PB=0. No routing, frequency or native work.
"""

from __future__ import annotations

import argparse
import cProfile
import json
import platform
import sys
from pathlib import Path
from time import perf_counter
from typing import cast

import benchmark_mc_execution as harness

import pyrorb
from pyrorb.monte_carlo_effective import sha256_file
from pyrorb.monte_carlo_plan import iter_saved_sample_records, read_sample_plan


def _measure(directory: Path, count: int) -> dict[str, object]:
    manifest = cast("dict[str, object]", json.loads(harness.BASELINE_MANIFEST.read_bytes()))
    recipe = dict(cast("dict[str, object]", manifest["saved_plan"]), event_count=count)
    # Reuse the retained fixture and request pipeline, not a second sampler/runner.
    harness._copy_saved_inputs(directory, manifest)  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    started = perf_counter()
    _, plan, samples = harness._saved_plan(directory, recipe)  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    plan_seconds = perf_counter() - started
    loaded = read_sample_plan(plan)
    started = perf_counter()
    validated = sum(1 for _ in iter_saved_sample_records(samples, loaded))
    sample_validation_seconds = perf_counter() - started
    if validated != count:
        message = "Saved sample validation did not exhaust the allocation"
        raise ValueError(message)
    absolute_config = directory / "mc-preburst-config.json"
    ratio_config = directory / "ratio-preburst.json"
    ratio = cast("dict[str, object]", json.loads(absolute_config.read_bytes()))
    cast("dict[str, object]", ratio["loss"])["depth_basis"] = "ratio_x_areal_reduced_design_depth"
    harness._write_json(ratio_config, ratio)  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    configs: dict[str, Path | None] = {"none": None}
    if count == 256:
        configs.update(as_exported_depth=absolute_config, ratio_x_areal_reduced_design_depth=ratio_config)
    receipts: list[dict[str, object]] = []
    for variant, config in configs.items():
        receipt, draws = harness._measure_saved_variant(  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
            directory, plan, samples, variant, config, recipe
        )
        if len({draw[0] for draw in draws}) != count or len({draw[2] for draw in draws}) != count:
            message = "Saved-plan preparation did not retain unique events and distinct sampled AEPs"
            raise ValueError(message)
        receipts.append(receipt)
    hashes = {path.name: sha256_file(path) for path in sorted(directory.iterdir()) if path.is_file()}
    if count == 256:
        expected = cast("dict[str, dict[str, str]]", manifest["generated_input_hashes"])["saved_plan"]
        if any(hashes[name] != digest for name, digest in expected.items()):
            message = "Frozen saved-plan bytes differ from the retained benchmark manifest"
            raise ValueError(message)
    return {
        "purpose": "saved_plan_ifd_preparation_only_not_routed",
        "python": sys.version,
        "platform": platform.platform(),
        "package_import": pyrorb.__file__,
        "events": count,
        "plan_creation_wall_seconds": plan_seconds,
        "sample_validation_wall_seconds": sample_validation_seconds,
        "variants": receipts,
        "sha256": hashes,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="new directory; never overwrite")
    parser.add_argument("--events", type=int, default=4096, choices=(256, 4096))
    parser.add_argument("--profile", action="store_true", help="separate instrumented run, not a timing trial")
    args = parser.parse_args(argv)
    directory = cast("Path", args.output).absolute()
    count = cast("int", args.events)
    directory.mkdir()
    if args.profile:
        profiler = cProfile.Profile()
        profiler.enable()
        try:
            report = _measure(directory, count)
        finally:
            profiler.disable()
            profiler.dump_stats(str(directory / "profile.pstats"))
    else:
        report = _measure(directory, count)
    report["instrumented"] = bool(args.profile)
    with (directory / "receipt.json").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
