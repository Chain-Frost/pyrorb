"""Build a synthetic standard RORB handoff without running a model."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from ryan_hydrology.bom_ifd import BoMIFD, read_bom_ifd_csv

from pyrorb.arr_patterns import Pattern, parse_pattern_csv
from pyrorb.native_export import (
    NativeCmdExportTarget,
    NativeExportEvent,
    NativeExportReceipt,
    NativeProjectAsset,
    NativeProjectMember,
    NativeProjectRainfall,
    NativeProjectRun,
    export_standard_cmd_project,
)
from pyrorb.project_json import SourceFile, import_rorb_project, write_project
from pyrorb.rorb_codec import serialize_cmd_par, serialize_design_stm
from pyrorb.rorb_ge_authoring import GeDrawing, GeNode, GeReach, serialize_catg_with_drawing
from pyrorb.rorb_model import RunModel, from_json

HERE = Path(__file__).parent
CRS = "EPSG:28350"
SOURCE_POINT = (400500, 6400000)
OUTLET_POINT = (403500, 6400000)
AREA_RING = (
    (400000, 6399750),
    (404000, 6399750),
    (404000, 6400250),
    (400000, 6400250),
    (400000, 6399750),
)
RAINFALL = NativeProjectRainfall(
    baseline="bom-ifd-2016",
    arf_applicability="Synthetic control with a prescribed uniform ARF of one; no regional ARF was estimated.",
    pattern_kind="point",
    pattern_region="SyntheticPoint",
)
RULE = "Median of member peaks per cell; retain original members and select critical duration by largest median."


def _source(path: Path, role: str) -> NativeProjectAsset:
    return NativeProjectAsset(
        role,
        SourceFile(path.name, hashlib.sha256(path.read_bytes()).hexdigest()),
        "PyRORB synthetic example, no external download",
    )


def _cmd_source(directory: Path) -> tuple[Path, RunModel]:
    model = from_json((HERE / "synthetic-run.json").read_text(encoding="utf-8"))
    if not isinstance(model, RunModel):
        message = "Expected the bundled complete synthetic RunModel"
        raise TypeError(message)
    drawing = GeDrawing(
        (GeNode("source", *SOURCE_POINT, "area_1"), GeNode("outlet", *OUTLET_POINT, outlet=True)),
        (GeReach("reach_1", (SOURCE_POINT, OUTLET_POINT)),),
        CRS,
        "m",
    )
    par, catg, storm = (directory / name for name in ("design.par", "catchment.catg", "design.stm"))
    par.write_bytes(serialize_cmd_par(model.parameters))
    catg.write_bytes(serialize_catg_with_drawing(model.catchment, drawing))
    storm.write_bytes(serialize_design_stm(model.storm))
    project = directory / "source.json"
    write_project(
        project,
        import_rorb_project(
            project, identifier="synthetic", rainfall_profile="legacy-rorb", parameters=par, catchment=catg, storm=storm
        ),
    )
    return project, model


def _feature(kind: str, coordinates: object, **properties: object) -> dict[str, object]:
    return {
        "type": "Feature",
        "geometry": {"type": kind, "coordinates": coordinates},
        "properties": properties,
    }


def _gis(directory: Path) -> tuple[NativeProjectAsset, ...]:
    converter = shutil.which("ogr2ogr")
    if converter is None:
        message = "The optional synthetic GIS example requires ogr2ogr on PATH"
        raise RuntimeError(message)
    layers = {
        "Catchment": (_feature("Polygon", (AREA_RING,), ID="synthetic", area_km2=2.0),),
        "Subareas": (
            _feature(
                "Polygon", (AREA_RING,), ID="area_1", area=2.0, SP=100.0, entry_node_id="source", outlet_id="outlet"
            ),
        ),
        "Reaches": (
            _feature(
                "LineString",
                (SOURCE_POINT, OUTLET_POINT),
                id="reach_1",
                t=1,
                s=0.01,
                from_node_id="source",
                to_node_id="outlet",
                length_km=3.0,
            ),
        ),
        "Nodes": (
            _feature("Point", SOURCE_POINT, id="source", out=0, subarea_id="area_1"),
            _feature("Point", OUTLET_POINT, id="outlet", out=1, subarea_id=None),
        ),
        "Centroids": (_feature("Point", (402000, 6400000), id="area_1", fi=100.0, entry_node_id="source"),),
    }
    assets: list[NativeProjectAsset] = []
    for layer, features in layers.items():
        geojson = directory / f"{layer}.geojson"
        gpkg = directory / f"{layer}.gpkg"
        geojson.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
        # The opt-in example invokes an installed GIS conversion tool with its own synthetic inputs.
        subprocess.run(  # noqa: S603 -- resolved ogr2ogr and fixed argument layout, no shell
            [converter, "-f", "GPKG", "-a_srs", CRS, "-lco", "FID=fid", str(gpkg), str(geojson), "-nln", layer],
            check=True,
            timeout=30,
        )
        assets.append(_source(gpkg, layer))
    return tuple(assets)


def _member(
    model: RunModel,
    pattern: Pattern,
    number: int,
    depth: Decimal,
    *,
    scenario: str,
    loss_case: str | None = None,
    sample: str | None = None,
) -> NativeProjectMember:
    raw_il = Decimal("0.5") if sample == "sample-01" else Decimal(2)
    preburst = Decimal(1) if sample is not None else Decimal(0)
    loss = replace(model.parameters.losses[0], initial_loss_mm=max(Decimal(0), raw_il - preburst))
    storm = replace(model.storm, depths_mm=(depth,), percentages=pattern.increments_percent)
    effective = replace(model, storm=storm, parameters=replace(model.parameters, losses=(loss,)))
    event_id = f"synthetic-{scenario}-aep01-60m-TP{number:02d}"
    if sample is not None:
        event_id = f"{event_id}-{loss_case}-{sample}"
    return NativeProjectMember(
        event=NativeExportEvent(event_id, effective),
        rainfall_aep_fraction=Decimal("0.01"),
        duration_min=60,
        tp_number=number,
        arr_tp_id=pattern.event_id,
        arf=Decimal(1),
        storm_initial_loss_mm=raw_il,
        preburst_deduction_mm=preburst,
        loss_case_id=loss_case,
        sample_id=sample,
    )


def _runs(
    model: RunModel, patterns: tuple[Pattern, ...], base: BoMIFD, future: BoMIFD, pattern_hash: str
) -> tuple[NativeProjectRun, ...]:
    baseline = replace(RAINFALL, ifd_source_sha256=base.sha256, pattern_source_sha256=pattern_hash)
    climate = replace(
        baseline,
        ifd_source_sha256=future.sha256,
        climate_horizon="2050",
        climate_ssp="SSP2-4.5",
        climate_policy="Authored future depth table supplies the full synthetic adjustment; no additional multiplier.",
    )
    base_depth = base.depth_mm_at(60, base.probability("1%"))
    future_depth = future.depth_mm_at(60, future.probability("1%"))
    return (
        NativeProjectRun(
            "design",
            "ensemble",
            baseline,
            tuple(_member(model, pattern, i, base_depth, scenario="ensemble") for i, pattern in enumerate(patterns, 1)),
            selection_rule=RULE,
        ),
        NativeProjectRun(
            "design",
            "climate_ensemble",
            climate,
            tuple(
                _member(model, pattern, i, future_depth, scenario="2050-SSP2-4.5")
                for i, pattern in enumerate(patterns, 1)
            ),
            selection_rule=RULE,
        ),
        NativeProjectRun(
            "draws",
            "conditional_monte_carlo",
            climate,
            (
                _member(model, patterns[0], 1, future_depth, scenario="mc", loss_case="empirical", sample="sample-01"),
                _member(model, patterns[0], 1, future_depth, scenario="mc", loss_case="empirical", sample="sample-02"),
            ),
            scenario_id="2050-SSP2-4.5",
        ),
    )


def build_standard_project(destination: Path, *, with_gis: bool = False) -> NativeExportReceipt:
    """Use the maintained codecs and package exporter with admitted synthetic inputs."""
    with TemporaryDirectory(prefix="pyrorb-synthetic-inputs-") as scratch:
        directory = Path(scratch)
        project, model = _cmd_source(directory)
        baseline = directory / "arr-design-synthetic-ifd.csv"
        climate = directory / "engineering-synthetic-near-ifd.csv"
        increments = directory / "arr-design-synthetic-patterns.csv"
        arr_hub = directory / "2026v1-minimal.txt"
        for target in (baseline, climate, increments):
            shutil.copyfile(HERE / target.name, target)
        shutil.copyfile(HERE.parent / "tests/fixtures/arr" / arr_hub.name, arr_hub)
        base = read_bom_ifd_csv(baseline)
        future = read_bom_ifd_csv(climate)
        pattern_set = parse_pattern_csv(increments.read_bytes(), kind="point")
        return export_standard_cmd_project(
            project,
            destination,
            target=NativeCmdExportTarget("cmd-6.44"),
            runs=_runs(model, pattern_set.patterns[:2], base, future, pattern_set.source_sha256),
            assets=(
                _source(baseline, "bom_ifd"),
                _source(climate, "bom_ifd"),
                _source(arr_hub, "arr_datahub"),
                _source(increments, "point_patterns"),
                *(_gis(directory) if with_gis else ()),
            ),
        )


def main() -> None:
    """Create a new synthetic RORB input tree, with optional authored GIS via GDAL."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--gis", action="store_true", help="also create and package synthetic GeoPackages with ogr2ogr")
    args = cli.parse_args()
    print(build_standard_project(args.destination, with_gis=args.gis).to_json(), end="")


if __name__ == "__main__":
    main()
