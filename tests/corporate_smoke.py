"""Standalone restricted-base smoke; run explicitly with Python -I -B -S.

No pytest, implicit source-checkout imports, optional dependencies, or native
RORB installation is needed. The explicit package root may be source or installed.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
import tempfile
from importlib.metadata import distributions
from pathlib import Path

OPTIONAL = (
    "numba",
    "numpy",
    "llvmlite",
    "pyarrow",
    "scipy",
    "mcp",
    "pyromb",
    "loguru",
    "pandas",
    "ryan_library",
)
FORBIDDEN_SUFFIXES = {".pyc", ".pyo", ".pyd", ".so", ".dll", ".dylib"}


def check_pure_tree(root: Path) -> None:
    """Reject bytecode and native extensions in the isolated package roots."""
    unexpected = [path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in FORBIDDEN_SUFFIXES]
    assert not unexpected, unexpected


def check_optional_absence() -> None:
    assert "pint" not in sys.modules, "Routing and design rainfall must not initialise Pint"
    assert all(importlib.util.find_spec(name) is None for name in OPTIONAL)
    assert not any(name.split(".")[0] in OPTIONAL for name in sys.modules)


def exercise(package_root: Path, examples: Path, wheel: Path, work: Path) -> dict[str, object]:
    # Imports intentionally follow explicit isolated sys.path setup in main.
    from ryan_core.functions.ensemble_statistics import summarise_ordered_peaks  # noqa: PLC0415
    from ryan_hydrology import bom_ifd  # noqa: PLC0415

    import pyrorb  # noqa: PLC0415
    from pyrorb import bom_ifd as legacy  # noqa: PLC0415
    from pyrorb.arr_design_batch import run_design_batch  # noqa: PLC0415
    from pyrorb.engine_execution import run_engine_project  # noqa: PLC0415
    from pyrorb.engine_provenance import verify_installed_wheel  # noqa: PLC0415
    from pyrorb.engine_types import CONSERVATIVE_ADAPTIVE_PROFILE, EngineSelection  # noqa: PLC0415
    from pyrorb.project_batch import ProjectBatchReport  # noqa: PLC0415
    from pyrorb.project_json import EmbeddedRun, Project, write_project  # noqa: PLC0415
    from pyrorb.rorb_codec import parse_catg, serialize_catg  # noqa: PLC0415
    from pyrorb.rorb_model import RunModel, from_json  # noqa: PLC0415
    from pyrorb.ryan_hydrology import build_gross_boundary  # noqa: PLC0415

    assert Path(pyrorb.__file__).resolve().is_relative_to(package_root)
    assert callable(build_gross_boundary)
    assert legacy.read_bom_ifd_csv is bom_ifd.read_bom_ifd_csv
    assert legacy.BoMIFD is bom_ifd.BoMIFD
    summary = summarise_ordered_peaks([0.1] * 5 + [0.2] * 5, "mean", "nearest_upper", selection="rounded_midpoint")
    assert summary.selected_value == 0.1
    digest = verify_installed_wheel(wheel)
    assert EngineSelection() == EngineSelection.for_engine("python-cmd")
    model = from_json((examples / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    project = work / "project.json"
    write_project(project, Project("restricted-base", "explicit", EmbeddedRun(model)))
    # The vendored writer must round-trip a typed model with no optional package,
    # whether running from the isolated source tree or the installed wheel.
    authored_catg = serialize_catg(model.catchment)
    assert parse_catg(authored_catg).model == model.catchment
    check_optional_absence()
    receipts: dict[str, object] = {"wheel_sha256": digest, "authored_catg": authored_catg.decode("utf-8")}
    for engine in ("python-cmd", "python"):
        selection = EngineSelection.for_engine(engine)
        supplied = run_engine_project(project, selection=selection, wheel_artifact=wheel)
        assert supplied.status == "computed_unvalidated"
        assert supplied.effective_selection == selection
        assert supplied.verified_wheel_sha256 == digest
        assert len(supplied.hydrographs) == 1
        flows = supplied.hydrographs[0].discharge_m3_s
        assert len(flows) == len(supplied.physical_time_hours) == 6
        assert all(math.isfinite(q) and q >= 0 for q in flows)
        assert max(flows) > 0
        config = work / f"{engine}.json"
        config.write_text(
            json.dumps(
                {
                    "format": "python-runoff-routing-arr2019-design",
                    "schema_version": 1,
                    "project": str(project),
                    "bom_ifd": str(examples / "arr-design-synthetic-ifd.csv"),
                    "temporal_patterns": str(examples / "arr-design-synthetic-patterns.csv"),
                    "pattern_kind": "point",
                    "temporal_region": "SyntheticPoint",
                    "arf_region": "South-West Western Australia",
                    "catchment_area_km2": "2",
                    "durations_min": [60],
                    "aep_labels": ["1%"],
                    "dry_tail_min": 120,
                    "engine": engine,
                    "numerical_profile": selection.numerical_profile,
                    "loss": {"mode": "project_il_cl"},
                }
            ),
            encoding="utf-8",
        )
        generated = run_design_batch(config)
        assert generated.succeeded
        assert len(generated.routed.outcomes) == 10
        for outcome in generated.routed.outcomes:
            assert outcome.status == "computed_unvalidated"
            assert outcome.effective_selection == selection
            assert len(outcome.hydrographs) == 1
            q = outcome.hydrographs[0].discharge_m3_s
            assert len(q) == len(outcome.physical_time_hours)
            assert max(q) > 0
            assert all(math.isfinite(value) and value >= 0 for value in q)
        receipts[engine] = {
            "supplied": ProjectBatchReport((supplied,)).to_json(),
            "generated": generated.routed.to_json(),
        }
    adaptive_selection = EngineSelection.for_engine("python", CONSERVATIVE_ADAPTIVE_PROFILE)
    adaptive = run_engine_project(project, selection=adaptive_selection, wheel_artifact=wheel)
    compatible = run_engine_project(project, selection=EngineSelection.for_engine("python"), wheel_artifact=wheel)
    assert adaptive.status == "computed_unvalidated"
    assert adaptive.effective_selection == adaptive_selection
    assert adaptive.physical_time_hours == compatible.physical_time_hours
    assert len(adaptive.hydrographs[0].discharge_m3_s) == len(adaptive.physical_time_hours)
    receipts["adaptive"] = ProjectBatchReport((adaptive,)).to_json()
    check_optional_absence()
    cmd = run_engine_project(project, cmd_implementation="numba", detailed_cmd_diagnostics=False)
    engineering = run_engine_project(
        project, selection=EngineSelection.for_engine("python"), reach_implementation="numba"
    )
    for rejected, engine, key, diagnostic in (
        (cmd, "python-cmd", "cmd_implementation", "cmd_compiled_dependency"),
        (engineering, "python", "reach_implementation", "reach_implementation_unavailable"),
    ):
        assert rejected.status == "unavailable_engine", rejected
        assert rejected.effective_selection.engine == engine
        assert not rejected.hydrographs
        assert rejected.effective_inputs[key] == "numba"
        assert rejected.diagnostics[0].code == diagnostic
        receipts[f"{engine}_compiled_refusal"] = diagnostic
    adaptive_compiled = run_engine_project(project, selection=adaptive_selection, reach_implementation="numba")
    assert adaptive_compiled.status == "unavailable_engine"
    assert adaptive_compiled.effective_selection == adaptive_selection
    assert not adaptive_compiled.hydrographs
    assert adaptive_compiled.effective_inputs["reach_implementation"] == "numba"
    assert adaptive_compiled.diagnostics[0].code == "reach_implementation_unavailable"
    receipts["adaptive_compiled_refusal"] = adaptive_compiled.diagnostics[0].code
    return receipts


def main() -> None:
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode) or sys.flags.optimize:
        message = "Run restricted smoke with Python -I -B -S and assertions enabled"
        raise RuntimeError(message)
    package_root, target, examples, wheel = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    assert not Path.cwd().is_relative_to(examples.parent), "Run from outside the checkout"
    check_pure_tree(package_root / "pyrorb")
    check_pure_tree(target)
    assert {item.metadata["Name"].lower().replace("-", "_") for item in distributions(path=[str(target)])} == {
        "pyrorb",
        "typing_extensions",
        "ryan_core",
        "ryan_hydrology",
        "pint",
        "flexcache",
        "flexparser",
        "platformdirs",
    }
    assert not (package_root / "pyrorb" / "_vendor" / "ryan_core").exists()
    sys.path[:0] = [str(package_root), str(target)]
    check_optional_absence()
    with tempfile.TemporaryDirectory() as scratch:
        receipt = exercise(package_root, examples, wheel, Path(scratch))
    receipt["dependencies"] = {
        dist.metadata["Name"]: dist.version
        for dist in distributions(path=[str(target)])
        if dist.metadata["Name"] != "pyrorb"
    }
    check_optional_absence()
    check_pure_tree(package_root / "pyrorb")
    check_pure_tree(target)
    print(json.dumps(receipt, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
