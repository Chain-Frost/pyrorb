"""Run bounded original RORBwin saved ensembles through existing project batches."""

from __future__ import annotations

import argparse
import hashlib
from decimal import Decimal
from pathlib import Path
from typing import Literal

from ._cmd644.precision import store
from .arr_arf import ARFCoefficients, calculate_arr2019_arf, legacy_datahub_coefficients
from .arr_import import parse_arr_txt
from .arr_patterns import PatternSet, parse_pattern_csv
from .arr_selection import select_arr2019_ensemble
from .bom_ifd import BoMIFD, BoMProbability, parse_bom_ifd_csv
from .par_project_import import resolve_par_reference_path
from .project_batch import ProjectBatchReport, ProjectEvent, run_project_events, write_batch_results
from .project_json import EmbeddedRun, LoadedProject, Project, project_to_json, read_bounded_source_bytes
from .rorb_codec import SourceDocument, parse_catg, serialize_design_stm
from .rorb_model import LossValue, ParameterSet, RoutingValue, RunModel, StormModel
from .rorb_readers.parameter_reader import SavedEnsembleSettings, parse_saved_ensemble_settings


def _read_dependency(par: Path, reference: str, override: Path | None, role: str) -> bytes:
    path = (
        override.absolute()
        if override is not None
        else resolve_par_reference_path(reference, role=role, base=par.parent, override_flag=f"--{role}")
    )
    return read_bounded_source_bytes(path)


def _normalised_region(region: str) -> str:
    return " ".join(region.casefold().replace("(", "").replace(")", "").split())


def _prepare_storms(
    settings: SavedEnsembleSettings,
    *,
    area: Decimal,
    source_ids: tuple[str, ...],
    ifd_data: bytes,
    data_hub_data: bytes,
    pattern_data: bytes,
) -> tuple[tuple[str, StormModel], ...]:
    ifd = parse_bom_ifd_csv(ifd_data)
    data_hub = parse_arr_txt(data_hub_data, legacy_profile="arr2016")
    factors = legacy_datahub_coefficients(data_hub)
    table = data_hub.legacy_arf
    if table is None or tuple(value for _, value in table.coefficients) != settings.arf_coefficients:
        message = "Saved ARF coefficients differ from the supplied Data Hub coefficients"
        raise ValueError(message)
    patterns = parse_pattern_csv(pattern_data, kind=settings.pattern_kind)
    regions = {pattern.region for pattern in patterns.patterns}
    declared = {
        _normalised_region(region.label)
        for region in data_hub.legacy_tp_regions
        if region.kind == settings.pattern_kind
    }
    if len(regions) != 1 or {_normalised_region(region) for region in regions} != declared:
        message = "Data Hub and temporal-pattern regions must agree"
        raise ValueError(message)
    if len(ifd.probabilities) < settings.last_probability_column or len(ifd.durations_min) < settings.last_duration_row:
        message = "Saved IFD selectors exceed the supplied table axes"
        raise ValueError(message)
    region = next(iter(regions))
    probabilities = ifd.probabilities[settings.first_probability_column - 1 : settings.last_probability_column]
    labels = ("50%", "0.5EY", "20%", "0.2EY", "10%", "5%", "2%", "1%", "1 in 200", "1 in 500")
    expected = labels[settings.first_probability_column - 7 : settings.last_probability_column - 6]
    if tuple(probability.label for probability in probabilities) != expected:
        message = "Saved probability columns do not resolve to the characterised BoM labels"
        raise NotImplementedError(message)
    durations = ifd.durations_min[settings.first_duration_row - 1 : settings.last_duration_row]
    point = settings.pattern_kind == "point"
    expected_durations = (
        (10, 15, 20, 25, 30, 45, 60, 90, 120, 180, 270, 360, 540, 720, 1080, 1440)
        if point
        else (720, 1080, 1440, 1800, 2160, 2880, 4320, 5760)
    )
    if durations != expected_durations:
        message = "The saved duration selectors must resolve to the characterised IFD rows"
        raise NotImplementedError(message)
    available = {pattern.duration_min for pattern in patterns.patterns}
    # RORBwin passes over the 30-hour IFD row when the source has no
    # pattern at that duration. Never substitute a different time grid.
    durations = tuple(duration for duration in durations if duration != 1800 or duration in available)
    return tuple(
        event
        for probability in probabilities
        for event in _prepare_probability(
            settings,
            probability,
            durations=durations,
            area=area,
            source_ids=source_ids,
            ifd=ifd,
            patterns=patterns,
            factors=factors,
            region=region,
        )
    )


def _probability_aep(probability: BoMProbability) -> Decimal:
    if probability.kind == "EY":
        return (1 - (-probability.value).exp()) * 100
    if probability.kind == "AEP_ONE_IN":
        return 100 / probability.value
    return probability.value


def _prepare_probability(
    settings: SavedEnsembleSettings,
    probability: BoMProbability,
    *,
    durations: tuple[int, ...],
    area: Decimal,
    source_ids: tuple[str, ...],
    ifd: BoMIFD,
    patterns: PatternSet,
    factors: ARFCoefficients,
    region: str,
) -> tuple[tuple[str, StormModel], ...]:
    point = settings.pattern_kind == "point"
    aep = _probability_aep(probability)
    band: Literal["frequent", "intermediate", "rare"] = (
        "frequent" if aep >= Decimal("14.4") else "intermediate" if aep >= 5 else "rare"
    )
    offset = {"frequent": 0, "intermediate": 10, "rare": 20}[band] if point else 0
    probability_id = probability.label.casefold().replace("%", "pct").replace(".", "p").replace(" ", "")
    storms: list[tuple[str, StormModel]] = []
    for duration in durations:
        ensemble = select_arr2019_ensemble(
            patterns,
            catchment_area_km2=area,
            duration_min=duration,
            aep_percent=aep,
            region=region,
            allow_unbanded_areal=True,
            saved_rorbwin_point=point,
            saved_rorbwin_aep_band=band,
        )
        if not point and ensemble.area_bin != ("500" if settings.subarea_count == 11 else "100"):
            message = "Saved standard-area selector 1 resolved outside the witnessed areal pattern bins"
            raise NotImplementedError(message)
        arf = calculate_arr2019_arf(
            catchment_area_km2=area,
            duration_min=duration,
            aep_percent=aep,
            coefficients=factors,
            allow_short_extrapolation=point and duration < 30,
            allow_rare_aep_extension=aep < 1,
        )
        point_depth = ifd.depth_mm_at(duration, probability)
        # RORBwin stores both factors and the resulting burst depth as
        # single precision before writing the two-decimal DESIGN value.
        depth = Decimal(store(store(float(point_depth)) * store(float(arf.factor)))).quantize(Decimal("0.01"))
        for ordinal, pattern in enumerate(ensemble.patterns, offset + 1):
            key = f"aep{probability_id}-{duration}min-tp{ordinal}"
            storms.append(
                (
                    key,
                    StormModel(
                        key,
                        (Decimal(pattern.timestep_min) / 60).quantize(Decimal("0.00001")),
                        settings.calculation_increments,
                        0,
                        pattern.increments_percent,
                        (depth,) * len(source_ids),
                        source_ids,
                    ),
                )
            )
    return tuple(storms)


def _load_saved_ensemble(
    parameters: Path,
    *,
    catchment: Path | None,
    ifd: Path | None,
    data_hub: Path | None,
    patterns: Path | None,
) -> tuple[LoadedProject, tuple[tuple[str, StormModel], ...]]:
    par = parameters.absolute()
    raw = read_bounded_source_bytes(par)
    settings = parse_saved_ensemble_settings(SourceDocument.from_bytes(raw).lines)
    cat_data = _read_dependency(par, settings.catchment_reference, catchment, "catchment")
    ifd_data = _read_dependency(par, settings.ifd_reference, ifd, "ifd")
    data = _read_dependency(par, settings.data_hub_reference, data_hub, "data-hub")
    pattern_data = _read_dependency(par, settings.pattern_reference, patterns, "patterns")
    catg = parse_catg(cat_data)
    source_ids = tuple(item.identifier for item in catg.model.subareas)
    if len(source_ids) != settings.subarea_count:
        message = f"Saved uniform ensemble requires {settings.subarea_count} CATG subareas"
        raise ValueError(message)
    prepared = _prepare_storms(
        settings,
        area=sum((item.area_km2 for item in catg.model.subareas), Decimal(0)),
        source_ids=source_ids,
        ifd_data=ifd_data,
        data_hub_data=data,
        pattern_data=pattern_data,
    )
    params = ParameterSet(
        settings.catchment_reference,
        "generated-design.stm",
        True,
        3,
        1,
        1,
        1,
        (RoutingValue(1, settings.kc, settings.m),),
        (LossValue(1, 1, settings.initial_loss_mm, settings.continuing_loss_mm_h),),
    )
    run = RunModel(params, catg.model, prepared[0][1])
    project = Project("saved-rorbwin-ensemble", "legacy-rorb", EmbeddedRun(run))
    hashes = tuple(
        (role, hashlib.sha256(payload).hexdigest())
        for role, payload in (
            ("parameters", raw),
            ("catchment", cat_data),
            ("ifd", ifd_data),
            ("data_hub", data),
            ("patterns", pattern_data),
        )
    )
    loaded = LoadedProject(
        project, run, project_to_json(project).encode(), hashes, catchment_source_dialect=catg.dialect
    )
    return loaded, prepared


def run_saved_ensemble(
    parameters: Path,
    *,
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> ProjectBatchReport:
    """Run one supported saved PAR with original resources and explicit relocation overrides."""
    par = parameters.absolute()
    loaded, prepared = _load_saved_ensemble(par, catchment=catchment, ifd=ifd, data_hub=data_hub, patterns=patterns)
    requests = (
        ProjectEvent(
            key,
            storm={
                "timestep_hours": str(storm.timestep_hours),
                "calculation_increments": storm.calculation_increments,
                "percentages": [str(value) for value in storm.percentages],
                "depths_mm": [str(value) for value in storm.depths_mm],
            },
        )
        for key, storm in prepared
    )
    return run_project_events(par, requests, _loaded_project=loaded)


def export_saved_ensemble_stms(
    parameters: Path,
    output_directory: Path,
    *,
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> tuple[Path, ...]:
    """Write canonical DESIGN STMs in event order to a new directory without routing."""
    _, prepared = _load_saved_ensemble(parameters, catchment=catchment, ifd=ifd, data_hub=data_hub, patterns=patterns)
    payloads = tuple((output_directory / f"{key}.stm", serialize_design_stm(storm)) for key, storm in prepared)

    output_directory.mkdir()
    created: list[Path] = []
    try:
        for path, payload in payloads:
            with path.open("xb") as stream:
                created.append(path)
                stream.write(payload)
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        output_directory.rmdir()
        raise
    return tuple(created)


def main(argv: list[str] | None = None) -> int:
    """Run or export the storms from an original saved RORBwin ensemble."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.saved_ensemble")
    parser.add_argument("parameters", type=Path)
    parser.add_argument("output", type=Path, help="new result prefix, or new directory with --stm-only")
    parser.add_argument("--stm-only", action="store_true", help="write DESIGN storm files without running an engine")
    for name in ("catchment", "ifd", "data-hub", "patterns"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.stm_only:
            export_saved_ensemble_stms(
                args.parameters,
                args.output,
                catchment=args.catchment,
                ifd=args.ifd,
                data_hub=args.data_hub,
                patterns=args.patterns,
            )
            return 0
        result = run_saved_ensemble(
            args.parameters,
            catchment=args.catchment,
            ifd=args.ifd,
            data_hub=args.data_hub,
            patterns=args.patterns,
        )
        write_batch_results(args.output, result)
    except (OSError, ValueError, NotImplementedError) as exc:
        parser.exit(1, f"Saved ensemble failed: {exc}\n")
    return 0 if result.succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())
