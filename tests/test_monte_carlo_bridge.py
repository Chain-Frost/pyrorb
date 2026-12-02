"""#149: B/C execution-boundary adapters, using the existing authored public sources.

The production B/C modules remain on their separate staging PRs. These tests
exercise the E contract without copying their sampler or estimator algorithms.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal, localcontext
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from pyrorb import monte_carlo_bridge
from pyrorb.arr_patterns import PatternKind, PatternSet, read_pattern_file
from pyrorb.bom_ifd import BoMIFD
from pyrorb.engine_types import EngineSelection
from pyrorb.monte_carlo_bridge import prepare_saved_sample_plan
from pyrorb.monte_carlo_effective import (
    MC_SAMPLE_DECIMAL_CONTEXT,
    EffectiveMCEvent,
    MCAllocation,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    PreparedARRMaterialiser,
    iter_effective_events,
    materialise_arr_sample,
    preparation_model_sha256,
    validate_effective_request,
    write_effective_request,
)
from pyrorb.monte_carlo_execution import execute_mc_request
from pyrorb.preparation_profile import DECIMAL_PREPARATION, FLOAT64_PREPARATION
from pyrorb.project_json import EmbeddedRun, Project, SourceFile, write_project
from pyrorb.rorb_model import RunModel, from_json

ROOT = Path(__file__).parents[1]
EXAMPLES = ROOT / "examples"


def _model() -> RunModel:
    model = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    return model


def test_explicit_zero_count_stratum_is_preserved_in_header_and_verification(tmp_path: Path) -> None:
    pattern = tmp_path / "patterns.csv"
    pattern.write_bytes((EXAMPLES / "arr-design-synthetic-patterns.csv").read_bytes())
    model = _model()

    event = materialise_arr_sample(
        model=model,
        pattern_set=read_pattern_file(pattern, kind="point"),
        pattern_source_order=1,
        sample_id="control-1",
        scenario_id="control",
        stratum_id="h1",
        stratum_mass=Decimal("0.6"),
        stratum_size=1,
        rainfall_aep_percent=Decimal(2),
        gross_depth_mm=Decimal(20),
        bom_source_sha256=hashlib.sha256(b"authored-draw").hexdigest(),
        arf_region="South-West Western Australia",
        storm_initial_loss_mm=Decimal(6),
        preburst_depth_mm=Decimal(0),
        preburst_policy="none",
        dry_tail_min=120,
    )
    header = MCRequestHeader(
        hashlib.sha256(b"bounded-plan").hexdigest(),
        "authored-analytic/1",
        (SourceFile("patterns.csv", hashlib.sha256(pattern.read_bytes()).hexdigest()),),
        (MCPopulation("control", 60, Decimal(1), Decimal(0), Decimal(0)),),
        1,
        preparation_model_sha256(model),
        (
            MCAllocation("control", 60, "h1", Decimal("0.6"), 1),
            MCAllocation("control", 60, "h2", Decimal("0.4"), 0),
        ),
    )
    request = tmp_path / "effective.jsonl"
    write_effective_request(request, header, (event,))
    stored, _ = validate_effective_request(request)
    assert stored.strata == header.strata
    assert stored.populations[0].rare_unmodelled_mass == 0
    assert len(tuple(iter_effective_events(request))) == 1


def _saved_bridge_samples(failure: str) -> tuple[SimpleNamespace, ...]:
    sample = SimpleNamespace(
        plan_id=hashlib.sha256(b"original-plan").hexdigest(),
        sample_id="mc:abcde123456:h1:00000000",
        scenario_id="control",
        duration_min=60,
        stratum_id="h1",
        aep_fraction=Decimal("0.02"),
        event_probability_weight=Decimal("0.1225"),
        gross_ifd_depth_mm=Decimal(20),
        tp_bin_id="rare",
        tp_event_id="0001",
        tp_source_order=1,
        storm_initial_loss_mm=Decimal(6),
    )
    samples = (
        sample,
        SimpleNamespace(
            **{
                **vars(sample),
                "sample_id": "mc:abcde123456:h1:00000001",
                "aep_fraction": Decimal("0.012345678901234567890123456789"),
                "tp_event_id": "0002",
                "tp_source_order": 2,
            }
        ),
        SimpleNamespace(
            **{
                **vars(sample),
                "sample_id": "mc:abcde123456:h1:00000002",
                "aep_fraction": Decimal("0.018"),
                "gross_ifd_depth_mm": Decimal("22.012345678901234567890123456789"),
            }
        ),
        SimpleNamespace(**{**vars(sample), "sample_id": "mc:abcde123456:h1:00000003"}),
    )
    if failure == "ordinal":
        samples[-1].tp_event_id = "0002"  # A warm source ordinal still needs per-draw ID validation.
    elif failure == "duplicate":
        samples[-1].sample_id = sample.sample_id
    elif failure == "allocation":
        samples[-1].event_probability_weight = Decimal("0.123")
    elif failure == "malformed":
        samples[-1].gross_ifd_depth_mm = Decimal("NaN")
    return samples


@pytest.mark.parametrize("research", [False, True])
@pytest.mark.parametrize(
    "failure",
    ["none", "ordinal", "duplicate", "allocation", "malformed", "missing", "exhaustion", "source", "transient_source"],
)
def test_stored_b_record_materialises_without_a_new_draw(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str, research: bool
) -> None:
    project = tmp_path / "project.json"
    write_project(project, Project("mc_bridge_control", "explicit", EmbeddedRun(_model())))
    pattern = tmp_path / "patterns.csv"
    pattern.write_bytes((EXAMPLES / "arr-design-synthetic-patterns.csv").read_bytes())
    ifd = tmp_path / "ifd.csv"
    ifd.write_bytes((EXAMPLES / "arr-design-synthetic-ifd.csv").read_bytes())
    samples = _saved_bridge_samples(failure)
    sample = samples[0]
    spec: dict[str, object] = {
        "policy": {"id": "monte-carlo-statistics/1", "version": "1", "status": "reviewed"},
        "scenario_id": "control",
        "duration_min": 60,
        "sources": {
            "ifd": hashlib.sha256(ifd.read_bytes()).hexdigest(),
            "temporal_patterns": hashlib.sha256(pattern.read_bytes()).hexdigest(),
        },
        "strata": [{"id": "h1", "aep_lower": "0.01", "aep_upper": "0.5", "probability_mass": "0.49", "count": 4}],
        "ifd": {},
        "fixed_parameters": [
            {"name": "kc", "value": "0.5", "unit": "model"},
            {"name": "m", "value": "1", "unit": "dimensionless"},
        ],
        "arf_policy": "catchment-wide-once-after-sampling-by-event-owner",
        "preburst_policy": "storm-IL-before-one-time-preburst-adjustment-by-event-owner",
    }
    domain = {
        "modelled_mass": "0.49",
        "lower_unmodelled_mass": "0.01",
        "upper_unmodelled_mass": "0.5",
    }

    class FakeB:
        def read_sample_plan(self, _path: Path) -> SimpleNamespace:
            return SimpleNamespace(
                plan_id=sample.plan_id,
                population_id=hashlib.sha256(b"synthetic-population").hexdigest(),
                parent_plan_id=None,
                spec=lambda: spec,
                to_dict=lambda: {"domain": domain},
            )

        def iter_saved_sample_records(self, _path: Path, _plan: SimpleNamespace) -> Iterator[SimpleNamespace]:
            yield from samples[:-1] if failure == "missing" else samples
            if failure == "exhaustion":
                message = "Saved sample iterator final check failed"
                raise MCInputError(message)
            if failure == "source":
                pattern.write_bytes(pattern.read_bytes() + b"\n")

        def ifd_from_bom(self, _source: BoMIFD | None, _duration: int) -> dict[str, object]:
            return {"interpolation": "z_linear_depth_v1", "points": [{"aep": "0.02", "depth_mm": "20"}]}

    spec["ifd"] = FakeB().ifd_from_bom(None, 60)
    monkeypatch.setattr(monte_carlo_bridge, "_sample_api", FakeB)
    if failure == "transient_source":

        def changed_read(path: Path, *, kind: PatternKind) -> PatternSet:
            original = path.read_bytes()
            try:
                path.write_bytes(original.replace(b"rare,10,90", b"rare,15,85", 1))
                return read_pattern_file(path, kind=kind)
            finally:
                path.write_bytes(original)

        monkeypatch.setattr(monte_carlo_bridge, "read_pattern_file", changed_read)
    request = tmp_path / "prepared.jsonl"
    profile = FLOAT64_PREPARATION if research else DECIMAL_PREPARATION
    prepare = partial(
        prepare_saved_sample_plan,
        project,
        tmp_path / "b.plan.json",
        tmp_path / "b.samples.jsonl",
        ifd_path=ifd,
        patterns_path=pattern,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        preparation_profile=profile,
        allow_research=research,
    )
    if failure != "none":
        messages = {
            "ordinal": "source ordinal",
            "duplicate": "Duplicate sample ID",
            "allocation": "stale weight",
            "malformed": "gross depth",
            "missing": "Missing explicit events",
            "exhaustion": "final check failed",
            "source": "source is missing, modified",
            "transient_source": "source changed after the saved sample-plan source check",
        }
        with pytest.raises(MCInputError, match=messages[failure]):
            prepare(request)
        assert not request.exists()
        return

    header = prepare(request)
    scalar = partial(
        materialise_arr_sample,
        model=_model(),
        pattern_set=read_pattern_file(pattern, kind="point"),
        scenario_id="control",
        stratum_id="h1",
        stratum_mass=Decimal("0.49"),
        stratum_size=4,
        bom_source_sha256=hashlib.sha256(ifd.read_bytes()).hexdigest(),
        arf_region="South-West Western Australia",
        preburst_depth_mm=Decimal(0),
        preburst_policy="none",
        dry_tail_min=120,
        preparation_profile=profile,
        allow_research=research,
    )
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        expected = tuple(
            scalar(
                pattern_source_order=row.tp_source_order,
                expected_original_tp_id=row.tp_event_id,
                tp_bin_id=row.tp_bin_id,
                sample_id=row.sample_id,
                rainfall_aep_percent=row.aep_fraction * 100,
                gross_depth_mm=row.gross_ifd_depth_mm,
                storm_initial_loss_mm=row.storm_initial_loss_mm,
            )
            for row in samples
        )
    scalar_request = tmp_path / "scalar.jsonl"
    write_effective_request(scalar_request, header, expected, allow_research=research)
    assert request.read_bytes() == scalar_request.read_bytes()
    assert validate_effective_request(request, allow_research=research) == validate_effective_request(
        scalar_request, allow_research=research
    )
    assert header.plan_sha256 == sample.plan_id
    assert header.populations[0].rare_unmodelled_mass == Decimal("0.01")
    assert header.populations[0].frequent_unmodelled_mass == Decimal("0.5")
    prepared = next(iter_effective_events(request, allow_research=research))
    assert prepared.sample_id == sample.sample_id
    assert prepared.event.event_id.startswith("mc-")
    assert prepared.tp_bin_id == sample.tp_bin_id
    assert prepared.original_tp_id == sample.tp_event_id
    assert prepared.tp_aep_band == "rare"
    assert prepared.preburst_depth_mm == 0
    if research:
        assert prepared.prepared_float64 is not None
        return
    ledger = tmp_path / "results.jsonl"
    result = execute_mc_request(project, request, ledger)
    assert result.complete
    assert json.loads(ledger.read_text().splitlines()[1])["status"] == "computed_unvalidated"
    _check_production_saved_plan(tmp_path, prepare, project, request)


def _check_production_saved_plan(
    tmp_path: Path, prepare: partial[MCRequestHeader], project: Path, decimal_request: Path
) -> None:
    engineering = EngineSelection.for_engine("python")
    request = tmp_path / "production-request.jsonl"
    header = prepare(request, preparation_profile=None, selection=engineering)
    assert header.production_engineering
    assert header.schema_version == 5
    original = tuple(iter_effective_events(decimal_request))
    direct = tuple(iter_effective_events(request))
    for before, after in zip(original, direct, strict=True):
        assert after.sample_id == before.sample_id
        assert after.original_tp_id == before.original_tp_id
        assert after.original_tp_order == before.original_tp_order
        assert after.probability_weight == before.probability_weight
        assert after.gross_depth_mm.as_tuple() == before.gross_depth_mm.as_tuple()
        assert after.rainfall_aep_percent.as_tuple() == before.rainfall_aep_percent.as_tuple()
    ledger = tmp_path / "production-results.jsonl"
    assert execute_mc_request(project, request, ledger, selection=engineering).complete


def test_prepared_pattern_reuse_is_bound_to_model_source_and_settings(tmp_path: Path) -> None:
    source = EXAMPLES / "arr-design-synthetic-patterns.csv"
    changed = tmp_path / "changed.csv"
    changed.write_bytes(source.read_bytes().replace(b"rare,10,90", b"rare,15,85", 1))
    model = _model()
    original = PreparedARRMaterialiser(
        model=model,
        pattern_set=read_pattern_file(source, kind="point"),
        bom_source_sha256=hashlib.sha256(b"synthetic-depth").hexdigest(),
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        preburst_depth_mm=Decimal(0),
        preburst_policy="none",
    )

    def draw(materialiser: PreparedARRMaterialiser, *, tp_bin_id: str = "rare") -> EffectiveMCEvent:
        return materialiser.materialise(
            pattern_source_order=1,
            sample_id="same-id",
            scenario_id="control",
            stratum_id="h1",
            stratum_mass=Decimal("0.5"),
            stratum_size=1,
            rainfall_aep_percent=Decimal("2.00"),
            gross_depth_mm=Decimal(20),
            storm_initial_loss_mm=Decimal(6),
            expected_original_tp_id="0001",
            tp_bin_id=tp_bin_id,
        )

    first = draw(original)
    assert first.event.storm is not None
    modified = replace(original, pattern_set=read_pattern_file(changed, kind="point"))
    other = draw(modified)
    assert other.original_tp_id == first.original_tp_id
    assert other.event.storm is not None
    assert first.event.storm["percentages"] == ["10", "90"]
    assert other.event.storm["percentages"] == ["15", "85"]
    area = replace(model.catchment.subareas[0], area_km2=Decimal(12))
    changed_model = replace(model, catchment=replace(model.catchment, subareas=(area,)))
    assert draw(replace(original, model=changed_model)).arf_factor != first.arf_factor
    with pytest.raises(MCInputError, match="source AEP category"):
        draw(original, tp_bin_id="frequent")
    with pytest.raises(MCInputError, match="source TP timestep"):
        draw(replace(original, dry_tail_min=1))
    invalid = tmp_path / "invalid.csv"
    invalid.write_bytes(source.read_bytes().replace(b"rare,10,90", b"rare,10,89.9", 1))
    bad_patterns = read_pattern_file(invalid, kind="point", rounding_budget_percent=Decimal("0.5"))
    with pytest.raises(MCInputError, match="exact original 100%"):
        draw(replace(original, pattern_set=bad_patterns))
    assert draw(original).digest() == first.digest()
