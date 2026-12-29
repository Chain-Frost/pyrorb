"""Authored controls for the bounded #189 areal sampling and saved execution."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from ryan_hydrology.bom_ifd import parse_bom_ifd_csv, read_bom_ifd_csv

from pyrorb.arr_arf import published_coefficients
from pyrorb.arr_patterns import parse_pattern_csv, read_pattern_file
from pyrorb.monte_carlo_bridge import prepare_saved_sample_plan
from pyrorb.monte_carlo_effective import (
    MCInputError,
    MCRequestHeader,
    iter_effective_events,
    validate_effective_request,
)
from pyrorb.monte_carlo_execution import execute_mc_request, iter_verified_mc_results, main, simulate_mc
from pyrorb.monte_carlo_frequency_bridge import frequency_from_rows, write_mc_frequency
from pyrorb.monte_carlo_native_frequency import (
    NATIVE_FREQUENCY_POLICY,
    NativeFrequencyAnchor,
    NativeFrequencyDivision,
    NativeFrequencyMetadata,
)
from pyrorb.monte_carlo_native_sampling import NativeARFSelection
from pyrorb.monte_carlo_plan import (
    SamplePlan,
    SamplePlanError,
    create_native_areal_sample_plan,
    interpolate_ifd_depth,
    inverse_storm_loss,
    iter_plan_samples,
    native_arr_initial_loss,
    native_rainfall_divisions,
    read_sample_plan,
    read_sample_records,
    select_temporal_pattern,
    validate_sample_records,
)
from pyrorb.project_json import EmbeddedRun, Project, load_project, write_project
from pyrorb.rorb_model import RunModel, from_json

REGION = "South-West Western Australia"


def test_saved_point_mc_bands_preserve_source_order_and_global_rank(tmp_path: Path) -> None:
    _, ifd_path, _, _ = _spec(tmp_path)
    ifd_path.write_bytes(ifd_path.read_bytes().replace(b"4EY", b"12EY"))
    rows = ["EventID,Duration,TimeStep,Region,AEP,Increments"]
    for group, band in enumerate(("frequent", "intermediate", "rare"), start=1):
        rows.extend(f"{100 * group + i},1440,60,Control,{band},100" + ",0" * 23 for i in range(1, 11))
    patterns = parse_pattern_csv("\n".join(rows).encode(), kind=None)
    arf = published_coefficients(REGION)
    datahub_sha = "3" * 64
    plan = create_native_areal_sample_plan(
        scenario_id="saved-point-control",
        duration_min=1440,
        ifd_source=read_bom_ifd_csv(ifd_path),
        pattern_source=patterns,
        pool_area_km2=Decimal(0),
        division_count=8,
        samples_per_division=10,
        seed=32,
        arf=NativeARFSelection.from_dict(
            {
                "source_kind": "datahub",
                "region": REGION,
                "source_id": datahub_sha,
                "values": [str(value) for value in arf.values],
            }
        ),
        initial_loss_mm=Decimal(10),
        continuing_loss_mm_h=Decimal(2),
        stochastic_initial_loss=True,
        saved_par_sha256="2" * 64,
        data_hub_sha256=datahub_sha,
    )
    assert select_temporal_pattern(plan, Decimal("0.032"), Decimal("0.1")) == ("intermediate", "202", 12)
    assert select_temporal_pattern(plan, Decimal("0.144"), Decimal("0.1")) == ("frequent", "102", 2)
    samples = tuple(iter_plan_samples(plan))
    assert {sample.tp_bin_id for sample in samples} == {"frequent", "intermediate", "rare"}
    assert all(sample.tp_pool_rank == sample.tp_source_order for sample in samples)
    validate_sample_records(plan, samples)

    spec: dict[str, Any] = plan.spec()
    assert spec["policy"]["version"] == "2"
    # Independent binary32 AEP percent conversion and scipy.special.ndtri.
    rare_centre, frequent_centre = 3.290526718128821, -4.370473041219553
    frequent_edge = frequent_centre - (rare_centre - frequent_centre) / 14
    assert float(spec["strata"][-1]["z_frequent"]) == pytest.approx(frequent_edge, abs=1e-9)

    legacy_strata = native_rainfall_divisions(spec["ifd"], 8, 10)
    with pytest.raises(SamplePlanError, match="source endpoint-centred finite grid"):
        SamplePlan.create({**spec, "strata": legacy_strata})

    spec["policy"]["version"] = "1"
    spec["strata"] = legacy_strata
    spec["tp_bins"][0]["aep_lower"] = legacy_strata[0]["aep_lower"]
    spec["tp_bins"][-1]["aep_upper"] = legacy_strata[-1]["aep_upper"]
    legacy = SamplePlan.create(spec)
    assert legacy.plan_id != plan.plan_id
    legacy_samples = tuple(iter_plan_samples(legacy))
    validate_sample_records(legacy, legacy_samples)


def _spec(root: Path, *, unity: bool = False) -> tuple[Path, Path, Path, dict[str, Any]]:
    project = root / "project.json"
    examples = Path(__file__).resolve().parents[1] / "examples"
    model = from_json((examples / "synthetic-run.json").read_text(encoding="utf-8").replace('"2.0"', '"158"'))
    assert isinstance(model, RunModel)
    write_project(project, Project("native_sampling", "explicit", EmbeddedRun(model)))
    ifd_path = root / "ifd.csv"
    ifd_path.write_text(
        "IFD Design Rainfall Depth (mm)\n"
        "Location Label:,AUTHORED #189 CONTROL\n"
        "Requested coordinate:,Latitude,-30.00500,Longitude,150.100\n"
        "Nearest grid cell:,Latitude,30.00500 (S),Longitude,150.100 (E)\n\n"
        "Duration,Duration in min,4EY,63.2%,10%,1%,0.05%\n"
        "24 hour,1440,22,29,51,88,142\n",
        encoding="utf-8",
    )
    patterns_path = root / "patterns.csv"
    rows = ["EventID,Duration,TimeStep,Region,Area,Increments"]
    for event_id, area, position in ((151, 200, 4), (34, 100, 7), (872, 200, 12), (49, 200, 17)):
        increments = ",".join("100" if index == position else "0" for index in range(24))
        rows.append(f"{event_id},1440,60,Control,{area},{increments}")
    patterns_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    bom = read_bom_ifd_csv(ifd_path)
    patterns = read_pattern_file(patterns_path, kind="areal")
    arf = published_coefficients(REGION)
    plan = create_native_areal_sample_plan(
        scenario_id="authored-native-control",
        duration_min=1440,
        ifd_source=bom,
        pattern_source=patterns,
        pool_area_km2=Decimal(200),
        division_count=10,
        samples_per_division=2,
        seed=42,
        arf=NativeARFSelection.from_dict(
            {
                "region": REGION,
                "source_kind": "unity" if unity else "published",
                "source_id": "explicit-unity" if unity else arf.origin,
                "values": [] if unity else [str(value) for value in arf.values],
            }
        ),
        initial_loss_mm=Decimal(9),
        continuing_loss_mm_h=Decimal("0.1"),
        stochastic_initial_loss=True,
    )
    return project, ifd_path, patterns_path, plan.spec()


def test_native_geometry_source_knots_and_rank(tmp_path: Path) -> None:
    _, _, _, spec = _spec(tmp_path)
    plan = SamplePlan.create(spec)
    first = spec["strata"][0]
    last = spec["strata"][-1]
    # R's qnorm(1-0.0005) and qnorm(exp(-4)), then a half-step on either end.
    assert float(first["z_rare"]) == pytest.approx(3.589436549, abs=1e-8)
    assert float(last["z_frequent"]) == pytest.approx(-2.388759800, abs=1e-8)
    assert Decimal(first["aep_lower"]) < Decimal("0.0005")
    assert Decimal(first["aep_upper"]) > Decimal("0.0005")
    assert interpolate_ifd_depth(plan, Decimal("0.632")) == Decimal(29)
    assert select_temporal_pattern(plan, Decimal("0.5"), Decimal(0)) == ("areal", "151", 1)
    assert select_temporal_pattern(plan, Decimal("0.5"), Decimal("0.5")) == ("areal", "872", 3)
    assert select_temporal_pattern(plan, Decimal("0.5"), Decimal(1)) == ("areal", "49", 4)
    assert [inverse_storm_loss(plan, Decimal(u))[0] for u in ("0", ".05", ".50", ".95", "1")] == [
        Decimal(v) for v in ("0.14", "0.265", "1", "2.725", "3.19")
    ]
    assert len(native_rainfall_divisions(spec["ifd"], 50, 1)) == 50
    samples = list(iter_plan_samples(plan))
    extended = plan.extend({row["id"]: 3 for row in spec["strata"]})
    assert extended.population_id == plan.population_id
    assert extended.plan_id != plan.plan_id
    by_id = {row.sample_id: row for row in iter_plan_samples(extended)}
    for row in samples:
        later = by_id[row.sample_id]
        assert later == replace(row, plan_id=later.plan_id, event_probability_weight=later.event_probability_weight)
    assert len(samples) == 20
    z = samples[0].rainfall_normal_z
    assert z is not None
    # Independent scipy.special.ndtri/ndtr edges, then log10-reciprocal-AEP depth.
    share = (float(z) - 2.9916169140217193) / (3.5894365489620697 - 2.9916169140217193)
    assert float(samples[0].gross_ifd_depth_mm) == pytest.approx(
        123.60183777338491 + share * (161.9084005362495 - 123.60183777338491), abs=1e-10
    )
    assert all(sample.rainfall_normal_z is not None and sample.tp_pool_rank in (1, 2, 3) for sample in samples)
    validate_sample_records(plan, samples)
    with pytest.raises(SamplePlanError, match="normal coordinate"):
        validate_sample_records(plan, [replace(samples[0], rainfall_normal_z=Decimal(0)), *samples[1:]])


def test_saved_plan_repeated_rare_depth_preserves_legacy_replay(tmp_path: Path) -> None:
    _, ifd_path, patterns_path, spec = _spec(tmp_path)
    raw = ifd_path.read_bytes().replace(b"1%,0.05%", b"1%,0.05%,0.05%").replace(b"51,88,142", b"51,88,142,142")
    ifd = parse_bom_ifd_csv(raw, allow_exact_terminal_repeat=True)
    assert ifd.terminal_probability_repeated
    plan = create_native_areal_sample_plan(
        scenario_id="repeated-edge",
        duration_min=1440,
        ifd_source=ifd,
        pattern_source=read_pattern_file(patterns_path, kind="areal"),
        pool_area_km2=Decimal(200),
        division_count=100,
        samples_per_division=2,
        seed=42,
        arf=NativeARFSelection.from_dict({**spec["native_arf"], "source_kind": "datahub", "source_id": "3" * 64}),
        initial_loss_mm=Decimal(9),
        continuing_loss_mm_h=Decimal("0.1"),
        stochastic_initial_loss=True,
        saved_par_sha256="2" * 64,
        data_hub_sha256="3" * 64,
    )
    settings: dict[str, Any] = plan.spec()
    assert settings["policy"]["version"] == "3"
    edge = settings["strata"][0]
    frequent_aep, rare_aep = Decimal(edge["aep_upper"]), Decimal(edge["aep_lower"])
    frequent_depth = interpolate_ifd_depth(plan, frequent_aep)
    extrapolated_depth = (
        Decimal(142)
        + Decimal(-54) * (Decimal("0.0005") / rare_aep).log10() / (Decimal("0.0005") / Decimal("0.01")).log10()
    )
    assert extrapolated_depth > 142
    settings["policy"]["version"] = "2"
    legacy = SamplePlan.create(settings)
    assert legacy.plan_id != plan.plan_id
    for original, rare_depth in ((plan, Decimal(142)), (legacy, extrapolated_depth)):
        restored = SamplePlan.from_dict(original.to_dict())
        samples = tuple(iter_plan_samples(restored))
        assert samples == tuple(iter_plan_samples(original))
        for sample in samples[:2]:
            assert sample.rainfall_normal_z is not None
            frequent_z, rare_z = Decimal(edge["z_frequent"]), Decimal(edge["z_rare"])
            fraction = (sample.rainfall_normal_z - frequent_z) / (rare_z - frequent_z)
            depth = frequent_depth + fraction * (rare_depth - frequent_depth)
            assert float(sample.gross_ifd_depth_mm) == pytest.approx(float(depth), abs=1e-10)
        validate_sample_records(restored, samples)


@pytest.mark.parametrize("unity", [False, True])
def test_native_plan_prepare_and_route(tmp_path: Path, unity: bool) -> None:
    project, ifd, patterns, spec = _spec(tmp_path, unity=unity)
    config = tmp_path / "spec.json"
    config.write_text(json.dumps(spec), encoding="utf-8")
    assert main(["plan", str(config), str(tmp_path / "study")]) == 0
    plan_path = tmp_path / "study.plan.json"
    samples_path = tmp_path / "study.samples.jsonl"
    plan = read_sample_plan(plan_path)
    samples = read_sample_records(samples_path, plan)
    request = tmp_path / "effective.jsonl"
    header = prepare_saved_sample_plan(
        project,
        plan_path,
        samples_path,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region=REGION,
        dry_tail_min=120,
    )
    replay, _ = validate_effective_request(request)
    assert replay == header
    assert header.native_sampling is not None
    assert header.native_sampling.area_km2 == 158
    assert header.native_sampling.tp_pool_area_km2 == 200
    events = list(iter_effective_events(request))
    assert [event.original_tp_id for event in events] == [sample.tp_event_id for sample in samples]
    for first, second in zip(events[::2], events[1::2], strict=True):
        assert first.arf_factor == second.arf_factor
        assert (first.arf_factor == 1) is unity
        assert first.native_draw is not None
    assert header.populations[0].rare_unmodelled_mass is not None
    assert header.populations[0].rare_unmodelled_mass < Decimal("0.0005")
    assert all(
        event.division_aep_percent is not None and event.division_aep_percent > Decimal("0.05") for event in events
    )
    ledger = tmp_path / "routed.jsonl"
    summary = execute_mc_request(project, request, ledger, workers=1)
    assert summary.complete
    with pytest.raises(ValueError, match="requires a separate frequency policy"):
        frequency_from_rows(header, ("unused",), iter(()), (0.01,))
    if unity:
        _check_native_frequency_workflow(project, config, ifd, patterns, request, ledger, header, spec)


def _check_native_frequency_workflow(
    project: Path,
    config: Path,
    ifd: Path,
    patterns: Path,
    request: Path,
    ledger: Path,
    header: MCRequestHeader,
    spec: dict[str, Any],
) -> None:
    """Use actual #189-generated events and #190 reporting, not a mock row stream."""
    context = header.native_sampling
    assert context is not None
    site = load_project(project).run.catchment.print_locations[0].identifier
    metadata = NativeFrequencyMetadata(
        header.plan_sha256,
        header.sample_population_id,
        "authored-native-control",
        1440,
        site,
        context.ifd_source_sha256,
        2,
        tuple(NativeFrequencyAnchor(anchor[0], float(anchor[3])) for anchor in context.ifd_anchors),
        tuple(
            NativeFrequencyDivision(row["id"], float(row["aep_upper"]), float(row["aep_lower"]))
            for row in reversed(spec["strata"])
        ),
    )
    receipt = write_mc_frequency(
        project,
        request,
        ledger,
        request.parent / "native-frequency",
        read_rows=iter_verified_mc_results,
        native_metadata=metadata,
    )
    assert receipt.point_results_complete
    report = json.loads(receipt.paths[0].read_text(encoding="utf-8"))
    assert report["result_policy_id"] == NATIVE_FREQUENCY_POLICY
    assert report["ifd_anchor_binding"] == "native_request_context"
    assert report["target_aeps_fractions"] == [anchor.aep for anchor in metadata.anchors[1:-1]]
    direct = simulate_mc(
        project,
        config,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region=REGION,
        dry_tail_min=120,
        native_metadata=metadata,
    )
    assert json.loads(json.dumps(direct["frequency_scopes"])) == report["frequency_scopes"]
    changed = replace(metadata.anchors[1], source_label="incorrect-label")
    mismatched = replace(metadata, anchors=(metadata.anchors[0], changed, *metadata.anchors[2:]))
    with pytest.raises(MCInputError, match="differ from the original IFD anchors"):
        frequency_from_rows(header, (site,), iter(()), native_metadata=mismatched)


def test_native_fixed_and_zero_initial_loss(tmp_path: Path) -> None:
    _, _, _, spec = _spec(tmp_path)
    spec["loss"] = native_arr_initial_loss(Decimal(0), stochastic=True)
    assert all(
        row.storm_initial_loss_mm == 0 and row.storm_il_ratio_to_median is not None and row.storm_il_ratio_to_median > 0
        for row in iter_plan_samples(SamplePlan.create(spec))
    )
    spec["loss"] = native_arr_initial_loss(Decimal(9), stochastic=False)
    assert all(
        row.storm_initial_loss_mm == 9 and row.storm_il_ratio_to_median == 1 and row.loss_uniform is None
        for row in iter_plan_samples(SamplePlan.create(spec))
    )


def test_native_configuration_and_complete_pool_are_required(tmp_path: Path) -> None:
    project, ifd, patterns, spec = _spec(tmp_path)
    spec["strata"][0]["count"] = 1
    with pytest.raises(SamplePlanError, match="equal allocations"):
        SamplePlan.create(spec)
    spec["strata"][0]["count"] = 2
    spec["native_arf"]["values"][0] = ".999"
    with pytest.raises(SamplePlanError, match="match the selected published vector"):
        SamplePlan.create(spec)
    spec["native_arf"]["source_kind"] = "authenticated-saved-vector"
    spec["native_arf"]["source_id"] = "a" * 64
    removed = spec["tp_bins"][0]["choices"].pop()
    assert removed["event_id"] == "49"
    for member in spec["tp_bins"][0]["choices"]:
        member["probability"] = "0.5"
    config = tmp_path / "spec.json"
    config.write_text(json.dumps(spec), encoding="utf-8")
    assert main(["plan", str(config), str(tmp_path / "omits-member")]) == 0
    with pytest.raises(MCInputError, match="complete ordered source group"):
        prepare_saved_sample_plan(
            project,
            tmp_path / "omits-member.plan.json",
            tmp_path / "omits-member.samples.jsonl",
            tmp_path / "out.jsonl",
            ifd_path=ifd,
            patterns_path=patterns,
            arf_region=REGION,
            dry_tail_min=120,
        )
