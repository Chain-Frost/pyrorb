"""Explicit, streaming Monte Carlo event boundary; no sampling or solver arithmetic.

#146 owns the stochastic sample-plan schema, probability-to-depth interpolation
and weights. This module accepts its independently materialised events, retains
the exact effective rainfall/loss inputs and prevents double application.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import re
import sys
from collections import defaultdict
from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import closing
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, InvalidOperation, Overflow, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Literal, Never, cast

from .arr_arf import (
    ARF_POLICY_VERSION,
    CMD_DIVISION_ARF_POLICY,
    EXTENDED_MC_ARF_POLICY,
    ARFCoefficients,
    ARFResult,
    PreparedARR2019ARF,
    apply_arr2019_arf_to_bom_storm,
    extended_mc_arf_evaluation_aep,
    published_coefficients,
)
from .arr_design_batch import PreburstProfile
from .arr_float64 import Float64Pattern
from .arr_losses import PreburstLossSelection, combined_storm_weights, explicit_preburst_increments
from .arr_patterns import Pattern, PatternSet, read_pattern_file
from .arr_preparation import (
    PreparedFloat64ARF,
    computed_decimal,
    engineering_storm_from_float64,
    prepare_float64_result,
)
from .arr_selection import arr2019_area_bin
from .arr_storm import RawHyetograph
from .bom_ifd import read_bom_ifd_csv
from .engine_provenance import identify_implementation
from .engineering_batch import ExplicitEvent
from .monte_carlo_native_sampling import (
    NATIVE_SAMPLING_POLICY,
    NativeSamplingContext,
    for_native_division,
    native_aep,
)
from .monte_carlo_plan import (
    native_areal_tp_bin,
    native_ifd_anchor_tokens,
    native_ifd_from_bom,
    native_rainfall_divisions,
)
from .preparation_profile import (
    DECIMAL_PREPARATION,
    DIRECT_RAINFALL_REPRESENTATION,
    FLOAT64_PREPARATION,
    PreparationProfile,
    PreparationProfileError,
    PreparedFloat64Rainfall,
    parse_preparation_profile,
)
from .project_batch import PreparedProjectEvent, ProjectEvent
from .project_json import SourceFile
from .rorb_model import RunModel
from .rorb_model import to_json as model_to_json
from .rorbwin_preburst import POLICY as RORBWIN_PREBURST_POLICY
from .rorbwin_preburst import GSAMZone, RORBwinPreburstPattern, select_rorbwin_preburst_pattern
from .single_storm import Losses, PreparedRainfallStorm
from .tuflow_rainfall import PreparedRainfallBoundary, build_prepared_tuflow_rainfall

EFFECTIVE_FORMAT = "python-runoff-routing-mc-effective-events"
EFFECTIVE_VERSION = 3
RESEARCH_EFFECTIVE_VERSION = 4
ENGINEERING_EFFECTIVE_VERSION = 5
NATIVE_EFFECTIVE_VERSION = 6
CONDITIONAL_PREBURST_POLICY = "conditional-fixed-preburst/1"
MAX_LINE_BYTES = 64 * 1024
MAX_EVENTS = 2_000_000
_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,127}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_CONTROL = re.compile(r"[\x00-\x1f]")
LossPolicy = Literal["none", "subtract_reject", "subtract_clamp", "complete_storm"]

# Explicit contexts, rather than ambient-context copies with only prec changed:
# a Python API caller may use directed rounding or enable Inexact traps.
MC_ARR_DECIMAL_CONTEXT = Context(prec=28, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Overflow])
MC_SAMPLE_DECIMAL_CONTEXT = Context(
    prec=60,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow],
)


class MCInputError(ValueError):
    """A malformed, stale or method-incompatible explicit MC request."""


def _fail(message: str) -> Never:
    raise MCInputError(message)


def require_mc_preparation(
    profile: object, *, allow_research: bool = False, production_engineering: bool = False
) -> None:
    """Admit float64 only for explicitly bound research or engineering requests."""
    if profile == DECIMAL_PREPARATION and not production_engineering:
        return
    if profile == FLOAT64_PREPARATION and (allow_research or production_engineering):
        if allow_research and production_engineering:
            _fail("Research and production engineering requests are distinct")
        return
    try:
        parse_preparation_profile(profile)
    except PreparationProfileError as exc:
        raise MCInputError(str(exc)) from exc
    _fail("float64/1 preparation is recognised but not admitted for MC execution")


def _decimal(value: object, label: str, *, positive: bool = False) -> Decimal:
    if not isinstance(value, str):
        _fail(f"{label} must be an exact decimal string")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        message = f"Invalid {label} decimal"
        raise MCInputError(message) from exc
    if not number.is_finite() or number < 0 or (positive and number == 0):
        _fail(f"{label} must be finite and {'positive' if positive else 'nonnegative'}")
    return number


def _id(value: object, label: str) -> str:
    if not isinstance(value, str) or _ID.fullmatch(value) is None:
        _fail(f"{label} must be a stable ASCII identifier")
    return value


def _has_control(value: str) -> bool:
    if type(value) is str:
        return _CONTROL.search(value) is not None
    return any(ord(char) < 32 for char in value)


def _name(value: object, label: str) -> str:
    """#146 plan/sample/policy identifiers need not be legal #119 event IDs."""
    if not isinstance(value, str) or not 1 <= len(value) <= 128 or value != value.strip():
        _fail(f"{label} must be nonempty, bounded, trimmed text")
    if _has_control(value):
        _fail(f"{label} cannot contain control characters")
    return value


def preparation_model_sha256(model: RunModel) -> str:
    """Hash the exact canonical routing, catchment, loss and storm source model."""
    return hashlib.sha256(model_to_json(model).encode("utf-8")).hexdigest()


def event_id_for_sample(sample_id: str) -> str:
    """Preserve legal IDs; deterministically map #146 colon IDs into the #119 ID alphabet."""
    _name(sample_id, "sample_id")
    if _ID.fullmatch(sample_id) is not None:
        return sample_id
    digest = hashlib.sha256(sample_id.encode("utf-8")).hexdigest()
    return f"mc-{digest}"


def _engine_initial_loss(policy: LossPolicy, storm_il: Decimal, depth: Decimal) -> Decimal:
    if policy == "complete_storm":
        return storm_il
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        return max(Decimal(0), storm_il - depth)


def _event_weight(mass: Decimal, size: int) -> Decimal:
    """Match #146's 60-digit decimal precision for w_h/n_h on extended plans."""
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        return mass / size


def _sum_precise(values: Iterable[Decimal]) -> Decimal:
    """Account for #146's 60-digit probability masses regardless of caller context."""
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        return sum(values, Decimal(0))


def _pattern_weights(values: list[object]) -> tuple[tuple[Decimal, ...], tuple[str, ...] | None]:
    # Exact token spelling, not Decimal equality, determines safe reuse.
    # Short patterns and arbitrary public API list/string subclasses keep the
    # scalar path. Never retain a reference to the caller's mutable list.
    if type(values) is list and len(values) >= 8 and all(type(value) is str for value in values):
        tokens = tuple(cast("list[str]", values))
        unique = dict.fromkeys(tokens)
        if len(unique) < len(tokens):
            parsed = {token: _decimal(token, "pattern percentage") for token in unique}
            return tuple(parsed[token] for token in tokens), tokens
    return tuple(_decimal(value, "pattern percentage") for value in values), None


def _burst_total(
    gross: Decimal, arf: Decimal, weights: tuple[Decimal, ...], tokens: tuple[str, ...] | None, bins: int
) -> Decimal:
    # The caller uses the existing fixed ARR Decimal context. Compute a
    # repeated increment on its first occurrence and sum every term in its
    # original order; neither regrouping nor count-times-weight is equivalent.
    if tokens is not None and type(gross) is Decimal and type(arf) is Decimal:
        terms: dict[str, Decimal] = {}

        def increments() -> Generator[Decimal, None, None]:
            for token, weight in zip(tokens[bins:], weights, strict=True):
                if token not in terms:
                    terms[token] = (gross * weight / 100) * arf
                yield terms[token]

        return sum(increments(), Decimal(0))
    gross_increments = (gross * value / 100 for value in weights)
    return sum((increment * arf for increment in gross_increments), Decimal(0))


def _depths_match(depths: list[object], total: Decimal) -> bool:
    if (
        type(depths) is list
        and len(depths) > 1
        and type(total) is Decimal
        and all(type(value) is str for value in depths)
    ):
        return not any(_decimal(value, "areal rainfall") != total for value in dict.fromkeys(cast("list[str]", depths)))
    return not any(_decimal(value, "areal rainfall") != total for value in depths)


def _int(value: object, label: str, *, max_value: int = MAX_EVENTS) -> int:
    if type(value) is not int or not 0 < value <= max_value:
        _fail(f"{label} must be a positive bounded integer")
    return value


def _sha(value: object, label: str) -> str:
    if not isinstance(value, str) or _SHA.fullmatch(value) is None:
        _fail(f"{label} must be a lowercase SHA-256")
    return value


def _obj(value: object, keys: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        _fail(f"{label} must be a JSON object")
    data = cast("dict[str, object]", value)
    if set(data) != keys:
        _fail(f"{label} has an unsupported shape; expected {sorted(keys)}")
    return data


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            _fail(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _constant(value: str) -> Never:
    _fail(f"Nonstandard JSON constant: {value}")


def parse_jsonl_line(raw: bytes) -> object:
    if not raw.endswith(b"\n") or not 1 <= len(raw) <= MAX_LINE_BYTES:
        _fail("Every effective-event JSONL record must end with newline and fit in 64 KiB")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    except (UnicodeError, ValueError, TypeError) as exc:
        message = "Malformed effective-event JSONL record"
        raise MCInputError(message) from exc


def encode_jsonl_line(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class MCPopulation:
    """Probability mass applies separately to every duration and scenario."""

    scenario_id: str
    duration_min: int
    modelled_mass: Decimal
    rare_unmodelled_mass: Decimal | None = None
    frequent_unmodelled_mass: Decimal | None = None

    def __post_init__(self) -> None:
        _name(self.scenario_id, "scenario_id")
        _int(self.duration_min, "duration_min", max_value=10080)
        if not self.modelled_mass.is_finite() or not 0 < self.modelled_mass <= 1:
            _fail("modelled_mass must be in (0, 1]; unmodelled tails are never normalised away")
        if (self.rare_unmodelled_mass is None) != (self.frequent_unmodelled_mass is None):
            _fail("Rare and frequent unmodelled mass must be supplied together")
        if (
            self.rare_unmodelled_mass is not None
            and self.frequent_unmodelled_mass is not None
            and (
                not self.rare_unmodelled_mass.is_finite()
                or not self.frequent_unmodelled_mass.is_finite()
                or self.rare_unmodelled_mass < 0
                or self.frequent_unmodelled_mass < 0
                or _sum_precise((self.modelled_mass, self.rare_unmodelled_mass, self.frequent_unmodelled_mass)) != 1
            )
        ):
            _fail("Modelled plus rare/frequent unmodelled probability mass must equal one")

    def to_dict(self) -> dict[str, object]:
        return {
            "scenario_id": self.scenario_id,
            "duration_min": self.duration_min,
            "modelled_mass": str(self.modelled_mass),
            "rare_unmodelled_mass": (str(self.rare_unmodelled_mass) if self.rare_unmodelled_mass is not None else None),
            "frequent_unmodelled_mass": (
                str(self.frequent_unmodelled_mass) if self.frequent_unmodelled_mass is not None else None
            ),
        }


@dataclass(frozen=True, slots=True)
class MCAllocation:
    """Full original #146 stratum mass, including explicitly zero sample allocations."""

    scenario_id: str
    duration_min: int
    stratum_id: str
    probability_mass: Decimal
    planned_samples: int

    def __post_init__(self) -> None:
        _name(self.scenario_id, "stratum scenario")
        _int(self.duration_min, "stratum duration", max_value=10080)
        _name(self.stratum_id, "stratum ID")
        if not self.probability_mass.is_finite() or not 0 < self.probability_mass <= 1:
            _fail("Stratum mass must be finite and positive")
        if type(self.planned_samples) is not int or not 0 <= self.planned_samples <= MAX_EVENTS:
            _fail("Planned samples must be a nonnegative bounded integer")

    def to_dict(self) -> dict[str, object]:
        return {
            "scenario_id": self.scenario_id,
            "duration_min": self.duration_min,
            "stratum_id": self.stratum_id,
            "probability_mass": str(self.probability_mass),
            "planned_samples": self.planned_samples,
        }


def _check_header_allocations(
    populations: tuple[MCPopulation, ...], allocations: tuple[MCAllocation, ...], event_count: int
) -> None:
    keys = {(a.scenario_id, a.duration_min, a.stratum_id) for a in allocations}
    if len(keys) != len(allocations):
        _fail("Duplicate original MC stratum allocation")
    declared = {(population.scenario_id, population.duration_min) for population in populations}
    if any((allocation.scenario_id, allocation.duration_min) not in declared for allocation in allocations):
        _fail("MC allocation refers to undeclared scenario/duration population")
    if sum(a.planned_samples for a in allocations) != event_count:
        _fail("Full MC allocation count differs from declared event population")
    for pop in populations:
        total = _sum_precise(
            a.probability_mass
            for a in allocations
            if (a.scenario_id, a.duration_min) == (pop.scenario_id, pop.duration_min)
        )
        if total != pop.modelled_mass:
            _fail("Full MC stratum masses differ from modelled population mass")


@dataclass(frozen=True, slots=True)
class MCRequestHeader:
    """The canonical sample plan remains with #146; this is its execution boundary."""

    plan_sha256: str
    policy_id: str
    source_files: tuple[SourceFile, ...]
    populations: tuple[MCPopulation, ...]
    event_count: int
    preparation_model_sha256: str
    strata: tuple[MCAllocation, ...] = ()
    sample_population_id: str | None = None
    parent_plan_sha256: str | None = None
    preparation_profile: PreparationProfile = field(default=DECIMAL_PREPARATION, kw_only=True)
    float64_context: MCFloat64Context | None = field(default=None, kw_only=True)
    native_sampling: NativeSamplingContext | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _require_context_profile(self.preparation_profile, self.float64_context)
        self._validate_native_context()
        if self.float64_context is not None:
            self.float64_context.validate_header(self)
        _sha(self.plan_sha256, "plan_sha256")
        _sha(self.preparation_model_sha256, "preparation_model_sha256")
        if self.sample_population_id is not None:
            _sha(self.sample_population_id, "sample_population_id")
        if self.parent_plan_sha256 is not None:
            _sha(self.parent_plan_sha256, "parent_plan_sha256")
        if self.parent_plan_sha256 == self.plan_sha256:
            _fail("An extended plan must have a new immutable revision hash")
        _name(self.policy_id, "policy_id")
        _int(self.event_count, "event_count")
        if not self.populations:
            _fail("At least one declared duration/scenario population is required")
        keys = tuple((item.scenario_id, item.duration_min) for item in self.populations)
        if len(set(keys)) != len(keys):
            _fail("Duplicate MC populations")
        if self.strata:
            _check_header_allocations(self.populations, self.strata, self.event_count)
        paths = tuple(item.path for item in self.source_files)
        if len(set(paths)) != len(paths):
            _fail("Duplicate source-file paths")

    def _validate_native_context(self) -> None:
        native = self.native_sampling
        if (native is not None) != (self.policy_id == NATIVE_SAMPLING_POLICY):
            _fail("Native effective requests require the versioned native preparation context")
        if native is None:
            return
        if (
            self.float64_context is not None
            or len(self.populations) != 1
            or not self.strata
            or self.populations[0].duration_min < 1440
            or not 0 < native.area_km2 <= 30000
            or self.sample_population_id is None
            or not {native.tp_source_sha256, native.ifd_source_sha256}.issubset(
                value.sha256 for value in self.source_files
            )
        ):
            _fail("Unsupported native effective-request context or source binding")

    @property
    def production_engineering(self) -> bool:
        return self.float64_context is not None and self.float64_context.production_engineering

    @property
    def schema_version(self) -> int:
        if self.native_sampling is not None:
            return NATIVE_EFFECTIVE_VERSION
        if self.production_engineering:
            return ENGINEERING_EFFECTIVE_VERSION
        return EFFECTIVE_VERSION if self.float64_context is None else RESEARCH_EFFECTIVE_VERSION

    def to_dict(self) -> dict[str, object]:
        # Version 3 encodes the established Decimal profile implicitly. Do not
        # add a selector to historical canonical bytes or hashes.
        return {
            "format": EFFECTIVE_FORMAT,
            "schema_version": self.schema_version,
            **(
                {
                    "preparation_profile": self.preparation_profile,
                    "preparation_context": self.float64_context.to_dict(),
                }
                if self.float64_context is not None
                else {}
            ),
            "plan_sha256": self.plan_sha256,
            "policy_id": self.policy_id,
            **({"native_sampling": self.native_sampling.to_dict()} if self.native_sampling is not None else {}),
            "source_files": [{"path": item.path, "sha256": item.sha256} for item in self.source_files],
            "populations": [item.to_dict() for item in self.populations],
            "event_count": self.event_count,
            "preparation_model_sha256": self.preparation_model_sha256,
            "strata": [item.to_dict() for item in self.strata],
            "sample_population_id": self.sample_population_id,
            "parent_plan_sha256": self.parent_plan_sha256,
        }


@dataclass(frozen=True, slots=True)
class MCPreburstCell:
    """Fixed source cell for conditional sensitivity across the persisted rainfall draws."""

    source_sha256: str
    table_aep_percent: Decimal
    percentile: int
    exported_mm: Decimal
    ratio: Decimal
    ratio_basis: bool
    profile: PreburstProfile | None
    native_pattern: RORBwinPreburstPattern | None = None

    def __post_init__(self) -> None:
        if self.native_pattern is not None and (not self.ratio_basis or self.profile is not None):
            _fail("RORBwin preburst requires a fixed ratio cell and automatic timing")

    @property
    def has_timing(self) -> bool:
        return self.profile is not None or self.native_pattern is not None

    @property
    def prefix_steps(self) -> int:
        if self.native_pattern is not None:
            return self.native_pattern.steps
        return len(self.profile.percentages) if self.profile else 0

    def prefix_steps_for_grid(self, duration: int, burst_bins: int) -> int:
        """Resolve prefix length using the sampled event's burst grid."""
        if self.native_pattern is not None:
            return self.native_pattern.steps_for_burst_bins(duration, burst_bins)
        return self.prefix_steps

    def prepare(
        self, duration: int, burst: Decimal, weights: tuple[Decimal, ...]
    ) -> tuple[Decimal, tuple[Decimal, ...], Decimal]:
        """Resolve depth and represented STM weights on the original burst grid."""
        if self.native_pattern is not None:
            return self.native_pattern.written_storm(duration, burst, self.ratio, weights)
        depth = self.ratio * burst if self.ratio_basis else self.exported_mm
        if self.profile is None:
            return depth, weights, burst
        if self.profile.timestep_min * len(weights) != duration:
            _fail("Preburst timestep differs from burst timestep")
        prefix = explicit_preburst_increments(depth, self.profile.percentages, self.profile.identifier)
        if depth == 0:
            return depth, weights, burst
        return depth, combined_storm_weights(burst, weights, prefix), burst + sum(prefix, Decimal(0))

    def to_dict(self) -> dict[str, object]:
        return {
            "source_sha256": self.source_sha256,
            "table_aep_percent": str(self.table_aep_percent),
            "percentile": self.percentile,
            "exported_mm": str(self.exported_mm),
            "ratio": str(self.ratio),
            "depth_basis": "ratio_x_areal_reduced_design_depth" if self.ratio_basis else "as_exported_depth",
            **(
                {"rorbwin_default": {"policy": RORBWIN_PREBURST_POLICY, "row": self.native_pattern.row_id}}
                if self.native_pattern is not None
                else {}
            ),
            "profile": None
            if self.profile is None
            else {
                "id": self.profile.identifier,
                "timestep_min": self.profile.timestep_min,
                "percentages": [str(value) for value in self.profile.percentages],
            },
        }

    @classmethod
    def from_dict(cls, raw: object) -> MCPreburstCell:
        keys = {"source_sha256", "table_aep_percent", "percentile", "exported_mm", "ratio", "depth_basis", "profile"}
        if isinstance(raw, dict) and "rorbwin_default" in raw:
            keys.add("rorbwin_default")
        data = _obj(cast("object", raw), keys, "preburst cell")
        native_pattern = None
        if "rorbwin_default" in data:
            native = _obj(data["rorbwin_default"], {"policy", "row"}, "RORBwin preburst timing")
            if native["policy"] != RORBWIN_PREBURST_POLICY:
                _fail("Unsupported RORBwin default preburst policy")
            native_pattern = RORBwinPreburstPattern(_name(native["row"], "RORBwin preburst row"))
        profile = None
        if data["profile"] is not None:
            timing = _obj(data["profile"], {"id", "timestep_min", "percentages"}, "preburst timing")
            values = timing["percentages"]
            if not isinstance(values, list):
                _fail("Preburst timing percentages must be a list")
            profile = PreburstProfile(
                _name(timing["id"], "profile"),
                _int(timing["timestep_min"], "step"),
                tuple(_decimal(v, "profile weight") for v in cast("list[object]", values)),
            )
        if data["depth_basis"] not in {"as_exported_depth", "ratio_x_areal_reduced_design_depth"} or data[
            "percentile"
        ] not in (10, 25, 50, 75, 90):
            _fail("Invalid conditional preburst depth basis or percentile")
        return cls(
            _sha(data["source_sha256"], "preburst source"),
            _decimal(data["table_aep_percent"], "cell AEP", positive=True),
            _int(data["percentile"], "percentile"),
            _decimal(data["exported_mm"], "exported depth"),
            _decimal(data["ratio"], "source ratio"),
            data["depth_basis"] == "ratio_x_areal_reduced_design_depth",
            profile,
            native_pattern,
        )


def _cell_digest(cell: MCPreburstCell | None) -> str | None:
    return None if cell is None else hashlib.sha256(encode_jsonl_line(cell.to_dict())).hexdigest()


def _research_runtime() -> tuple[str, ...]:
    if (sys.float_info.radix, sys.float_info.mant_dig, sys.float_info.max_exp) != (2, 53, 1024):
        _fail("Research preparation requires IEEE binary64")
    return (platform.python_implementation(), sys.version, sys.platform, platform.machine(), *platform.libc_ver())


@dataclass(frozen=True, slots=True)
class MCFloat64Context:
    """Exact source/settings identity of a research-only version-4 request.

    The selected profile does not change the routing engine. Caches retain only
    admitted invariant operands within this context, never a varying-AEP factor.
    """

    area_km2: Decimal
    arf_region: str
    model_sha256: str
    bom_source_sha256: str
    pattern_source_sha256: str
    continuing_loss: Decimal
    subarea_count: int
    dry_tail_min: int
    loss_policy: LossPolicy
    preburst_cell_sha256: str | None
    production_engineering: bool = field(default=False, kw_only=True)
    extended_arf: bool = field(default=False, kw_only=True)
    _validated_cell: MCPreburstCell | None = field(init=False, default=None, repr=False, compare=False)
    _decoded_cell: tuple[bytes, MCPreburstCell] | None = field(init=False, default=None, repr=False, compare=False)
    _runtime: tuple[str, ...] = field(init=False, repr=False)
    _implementation_revision: str = field(init=False, repr=False)
    _digest: str = field(init=False, repr=False)
    _arf: dict[int, PreparedFloat64ARF] = field(
        default_factory=dict[int, PreparedFloat64ARF], init=False, repr=False, compare=False
    )
    _patterns: dict[tuple[str, ...], Float64Pattern] = field(
        default_factory=dict[tuple[str, ...], Float64Pattern], init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        for value in (self.model_sha256, self.bom_source_sha256, self.pattern_source_sha256):
            _sha(value, "research source identity")
        if self.preburst_cell_sha256 is not None:
            _sha(self.preburst_cell_sha256, "research preburst identity")
        if self.extended_arf and self.loss_policy != "none":
            _fail("Extended MC ARF currently requires the explicit no-preburst case")
        if self.loss_policy not in {"none", "complete_storm"} or (self.loss_policy == "complete_storm") != (
            self.preburst_cell_sha256 is not None
        ):
            _fail("Float64 research admits no-preburst or an explicitly bound complete storm only")
        if not self.area_km2.is_finite() or not 0 < self.area_km2 <= 30000:
            _fail("Invalid float64 research catchment area")
        _decimal(str(self.continuing_loss), "research continuing loss")
        _int(self.subarea_count, "research subarea count")
        if type(self.dry_tail_min) is not int or not 0 <= self.dry_tail_min <= MAX_EVENTS:
            _fail("Invalid float64 research dry tail")
        object.__setattr__(self, "_runtime", _research_runtime())
        object.__setattr__(self, "_implementation_revision", identify_implementation().revision)
        object.__setattr__(self, "_digest", hashlib.sha256(encode_jsonl_line(self.to_dict())).hexdigest())

    @property
    def digest(self) -> str:
        return self._digest

    def to_dict(self) -> dict[str, object]:
        coefficients = published_coefficients(self.arf_region)
        return {
            "scientific_method": EXTENDED_MC_ARF_POLICY if self.extended_arf else ARF_POLICY_VERSION,
            "coefficient_origin": coefficients.origin,
            "coefficient_values": [str(value) for value in coefficients.values],
            "representation_policy": (
                DIRECT_RAINFALL_REPRESENTATION if self.production_engineering else "original-burst-percent/1"
            ),
            "evidence_status": (
                "engineering_computed_unvalidated" if self.production_engineering else "research_only_not_admitted"
            ),
            "runtime": list(self._runtime),
            "implementation_revision": self._implementation_revision,
            "area_km2": str(self.area_km2),
            "arf_region": self.arf_region,
            "model_sha256": self.model_sha256,
            "bom_source_sha256": self.bom_source_sha256,
            "pattern_source_sha256": self.pattern_source_sha256,
            "continuing_loss": str(self.continuing_loss),
            "subarea_count": self.subarea_count,
            "dry_tail_min": self.dry_tail_min,
            "loss_policy": self.loss_policy,
            "preburst_cell_sha256": self.preburst_cell_sha256,
        }

    @classmethod
    def from_dict(cls, raw: object, *, production_engineering: bool = False) -> MCFloat64Context:
        data = _obj(
            raw,
            {
                "scientific_method",
                "coefficient_origin",
                "coefficient_values",
                "representation_policy",
                "evidence_status",
                "runtime",
                "implementation_revision",
                "area_km2",
                "arf_region",
                "model_sha256",
                "bom_source_sha256",
                "pattern_source_sha256",
                "continuing_loss",
                "subarea_count",
                "dry_tail_min",
                "loss_policy",
                "preburst_cell_sha256",
            },
            "float64 research preparation context",
        )
        policy = data["loss_policy"]
        tail = data["dry_tail_min"]
        if not isinstance(policy, str) or policy not in {"none", "complete_storm"} or type(tail) is not int:
            _fail("Unsupported research preparation policy or dry tail")
        context = cls(
            _decimal(data["area_km2"], "research area", positive=True),
            _name(data["arf_region"], "research ARF region"),
            _sha(data["model_sha256"], "research model"),
            _sha(data["bom_source_sha256"], "research BoM"),
            _sha(data["pattern_source_sha256"], "research TP"),
            _decimal(data["continuing_loss"], "research continuing loss"),
            _int(data["subarea_count"], "research subarea count"),
            tail,
            cast("LossPolicy", policy),
            None
            if data["preburst_cell_sha256"] is None
            else _sha(data["preburst_cell_sha256"], "research preburst cell"),
            production_engineering=production_engineering,
            extended_arf=data["scientific_method"] == EXTENDED_MC_ARF_POLICY,
        )
        if context.to_dict() != data:
            _fail("Float64 research method, coefficient, token, code or runtime identity mismatch")
        return context

    def validate_model(self, model: RunModel) -> None:
        """Check derived context values, not merely the asserted base hash."""
        if (
            self.model_sha256 != preparation_model_sha256(model)
            or self.area_km2 != _sum_precise(area.area_km2 for area in model.catchment.subareas)
            or self.subarea_count != len(model.storm.subarea_ids)
            or str(self.continuing_loss) != str(model.parameters.losses[0].continuing)
        ):
            _fail("Float64 preparation context differs from the actual source model")

    def validate_header(self, header: MCRequestHeader) -> None:
        if self.extended_arf != (header.policy_id == EXTENDED_MC_ARF_POLICY):
            _fail("Float64 preparation ARF policy differs from its request")
        if self.model_sha256 != header.preparation_model_sha256:
            _fail("Float64 research model identity differs from request")
        hashes = [source.sha256 for source in header.source_files]
        if self.bom_source_sha256 == self.pattern_source_sha256 or any(
            hashes.count(value) != 1 for value in (self.bom_source_sha256, self.pattern_source_sha256)
        ):
            _fail("Float64 research requires unambiguous original BoM and TP sources")

    def validate_cell(self, policy: LossPolicy, cell: MCPreburstCell | None) -> None:
        if policy != self.loss_policy:
            _fail("Float64 research preburst loss policy mismatch")
        if cell is self._validated_cell and (cell is not None or self.preburst_cell_sha256 is None):
            return
        if _cell_digest(cell) != self.preburst_cell_sha256:
            _fail("Float64 research preburst source or loss policy mismatch")
        if cell is not None and cell.profile is not None:
            with localcontext(MC_ARR_DECIMAL_CONTEXT):
                explicit_preburst_increments(Decimal(0), cell.profile.percentages, cell.profile.identifier)
        object.__setattr__(self, "_validated_cell", cell)

    def decode_cell(self, raw: object) -> MCPreburstCell:
        """Reuse the fixed source cell only on exact canonical JSON token identity."""
        encoded = encode_jsonl_line(raw)
        cached = self._decoded_cell
        if cached is not None and encoded == cached[0]:
            return cached[1]
        cell = MCPreburstCell.from_dict(raw)
        self.validate_cell(self.loss_policy, cell)
        object.__setattr__(self, "_decoded_cell", (encoded, cell))
        return cell

    def _pattern(self, values: tuple[Decimal, ...]) -> Float64Pattern:
        key = tuple(str(value) for value in values)
        prepared = self._patterns.get(key)
        if prepared is None:
            if not values or _sum_precise(values) != 100:
                _fail("Research requires exact original burst percentages")
            prepared = Float64Pattern.from_admitted(values)
            if sum((Fraction(value) for value in values), Fraction(0)) != 100:
                _fail("Float64 research source percentages do not sum exactly to 100")
            if len(self._patterns) < 128:
                self._patterns[key] = prepared
        return prepared

    def _factor(self, duration_min: int, aep_percent: Decimal) -> float:
        prepared = self._arf.get(duration_min)
        if prepared is None:
            prepared = PreparedFloat64ARF(self.area_km2, duration_min, published_coefficients(self.arf_region))
            if len(self._arf) < 128:
                self._arf[duration_min] = prepared
        if not self.extended_arf:
            return prepared.calculate(aep_percent)
        return prepared.calculate(extended_mc_arf_evaluation_aep(aep_percent), allow_rare_aep_extension=True)

    def prepare(
        self,
        duration_min: int,
        aep_percent: Decimal,
        depth: Decimal,
        weights: tuple[Decimal, ...],
        cell: MCPreburstCell | None,
    ) -> PreparedFloat64Rainfall:
        """Recompute the named arithmetic from original source operands."""
        self.validate_cell(self.loss_policy, cell)
        # _pattern validates exact percentage closure on a token-keyed cache miss.
        pattern = self._pattern(weights)
        factor = self._factor(duration_min, aep_percent)
        if cell is None:
            return prepare_float64_result(pattern, depth, factor)
        timing = cell.profile
        if timing is None or timing.timestep_min * len(weights) != duration_min:
            _fail("Float64 research complete storm requires the original preburst grid")
        return prepare_float64_result(
            pattern,
            depth,
            factor,
            preburst_pattern=self._pattern(timing.percentages),
            preburst_depth_mm=cell.exported_mm,
            preburst_ratio=cell.ratio if cell.ratio_basis else None,
        )


def _require_context_profile(profile: PreparationProfile, context: MCFloat64Context | None) -> None:
    if context is not None and profile != FLOAT64_PREPARATION:
        _fail("Preparation context is inconsistent with the selected profile")
    production = context is not None and context.production_engineering
    require_mc_preparation(
        profile, allow_research=context is not None and not production, production_engineering=production
    )


@dataclass(frozen=True, slots=True)
class NativeSampleDraw:
    """Source-pool rank and unrounded normal coordinate and IL factor used by this event."""

    normal_z: Decimal
    pool_rank: int
    loss_factor: Decimal

    def __post_init__(self) -> None:
        if not self.normal_z.is_finite() or not -50 <= self.normal_z <= 50:
            _fail("Invalid native sample normal coordinate")
        _int(self.pool_rank, "native pool rank", max_value=4096)
        if not self.loss_factor.is_finite() or not Decimal("0.14") <= self.loss_factor <= Decimal("3.19"):
            _fail("Native IL factor is outside the admitted ARR inverse")

    def to_dict(self) -> dict[str, object]:
        return {"normal_z": str(self.normal_z), "pool_rank": self.pool_rank, "loss_factor": str(self.loss_factor)}

    @classmethod
    def from_dict(cls, raw: object) -> NativeSampleDraw:
        data = _obj(raw, {"normal_z", "pool_rank", "loss_factor"}, "native sample draw")
        try:
            normal_z = Decimal(_name(data["normal_z"], "native normal coordinate"))
        except InvalidOperation as exc:
            message = "Invalid native sample normal coordinate"
            raise MCInputError(message) from exc
        return cls(
            normal_z, _int(data["pool_rank"], "native pool rank"), _decimal(data["loss_factor"], "native IL factor")
        )


@dataclass(frozen=True, slots=True)
class EffectiveMCEvent:
    """A completed B draw with once-applied ARF and burst IL, ready for the #119 runner."""

    sample_id: str
    scenario_id: str
    duration_min: int
    stratum_id: str
    stratum_mass: Decimal
    stratum_size: int
    probability_weight: Decimal
    original_tp_id: str
    original_tp_order: int
    rainfall_aep_percent: Decimal
    gross_depth_mm: Decimal
    arf_factor: Decimal
    storm_initial_loss_mm: Decimal
    preburst_depth_mm: Decimal
    loss_policy: LossPolicy
    event: ProjectEvent
    native_draw: NativeSampleDraw | None = field(default=None, kw_only=True)
    tp_source_kind: str | None = None
    tp_aep_band: str | None = None
    tp_area_bin: str | None = None
    tp_region: str | None = None
    tp_bin_id: str | None = None
    preburst_cell: MCPreburstCell | None = None
    preparation_profile: PreparationProfile = field(default=DECIMAL_PREPARATION, kw_only=True)
    float64_context: MCFloat64Context | None = field(default=None, kw_only=True)
    extended_arf: bool = field(default=False, kw_only=True)
    division_aep_percent: Decimal | None = field(default=None, kw_only=True)
    prepared_float64: PreparedFloat64Rainfall | None = field(init=False, default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require_context_profile(self.preparation_profile, self.float64_context)
        if self.float64_context is not None and self.extended_arf != self.float64_context.extended_arf:
            _fail("Effective MC event ARF policy differs from its float64 context")
        if self.extended_arf and self.loss_policy != "none":
            _fail("Extended MC ARF currently requires the explicit no-preburst case")
        self._validate_identity()
        self._validate_probabilities()
        if self.division_aep_percent is not None:
            with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
                upper = self.division_aep_percent
                if (
                    not self.extended_arf
                    or self.float64_context is not None
                    or not upper.is_finite()
                    or not self._division_contains_draw(upper)
                ):
                    _fail("Invalid division ARF boundary or preparation profile")
        if self.native_draw is not None and self.division_aep_percent is None:
            _fail("Native draw provenance requires a declared division")
        self._validate_preburst()
        self._validate_overrides()

    def _division_contains_draw(self, upper: Decimal) -> bool:
        lower = upper - self.stratum_mass * 100
        if self.native_draw is None:
            return lower < self.rainfall_aep_percent < upper < 100
        return (
            lower <= self.rainfall_aep_percent <= upper < 100
            and self.rainfall_aep_percent == native_aep(self.native_draw.normal_z) * 100
        )

    def _validate_identity(self) -> None:
        for value, label in (
            (self.sample_id, "sample_id"),
            (self.scenario_id, "scenario_id"),
            (self.stratum_id, "stratum_id"),
        ):
            _name(value, label)
        _int(self.duration_min, "duration_min", max_value=10080)
        _int(self.stratum_size, "stratum_size")
        _int(self.original_tp_order, "original_tp_order")
        if not self.original_tp_id or _has_control(self.original_tp_id):
            _fail("An original TP source identifier is mandatory")
        for value, name in (
            (self.tp_source_kind, "tp_source_kind"),
            (self.tp_aep_band, "tp_aep_band"),
            (self.tp_area_bin, "tp_area_bin"),
            (self.tp_region, "tp_region"),
            (self.tp_bin_id, "tp_bin_id"),
        ):
            if value is not None:
                _name(value, name)
        if self.tp_source_kind is not None and self.tp_source_kind not in {"point", "areal"}:
            _fail("The recorded temporal-pattern source kind must be point or areal")
        if self.event.event_id != event_id_for_sample(self.sample_id) or self.event.routing is not None:
            _fail("MC event ID must be the stable mapping of its sample ID; routing must remain fixed")

    def _validate_probabilities(self) -> None:
        if (
            not all(
                value.is_finite()
                for value in (
                    self.stratum_mass,
                    self.probability_weight,
                    self.rainfall_aep_percent,
                    self.gross_depth_mm,
                    self.arf_factor,
                    self.storm_initial_loss_mm,
                    self.preburst_depth_mm,
                )
            )
            or not 0 < self.stratum_mass <= 1
            or not 0 < self.probability_weight <= 1
            or self.probability_weight != _event_weight(self.stratum_mass, self.stratum_size)
            or not self._rainfall_aep_admitted()
            or self.gross_depth_mm < 0
            or not 0 <= self.arf_factor <= 1
            or self.storm_initial_loss_mm < 0
            or self.preburst_depth_mm < 0
        ):
            _fail("Invalid MC probability, rainfall/ARF or storm-loss values")

    @property
    def arf_policy(self) -> str:
        """Identify the rainfall arithmetic recorded for this event."""
        if not self.extended_arf:
            return ARF_POLICY_VERSION
        return CMD_DIVISION_ARF_POLICY if self.division_aep_percent is not None else EXTENDED_MC_ARF_POLICY

    def _rainfall_aep_admitted(self) -> bool:
        if self.native_draw is not None:
            return 0 < self.rainfall_aep_percent < 100
        if self.extended_arf:
            return Decimal("0.05") <= self.rainfall_aep_percent < 100
        return 1 <= self.rainfall_aep_percent <= 50

    def _validate_preburst(self) -> None:
        if self.loss_policy not in {"none", "subtract_reject", "subtract_clamp", "complete_storm"}:
            _fail("Unsupported preburst transformation policy")
        if (self.loss_policy == "complete_storm") != (self.preburst_cell is not None and self.preburst_cell.has_timing):
            _fail("Complete storm requires a declared profile, reserved for gross preburst rainfall")
        if self.loss_policy == "none" and self.preburst_depth_mm != 0:
            _fail("No-preburst policy cannot consume a positive preburst depth")
        if self.loss_policy == "subtract_reject" and self.preburst_depth_mm > self.storm_initial_loss_mm:
            _fail("Preburst exceeds sampled storm IL; explicit clamp policy required")

    def _validate_overrides(self) -> None:
        if self.event.storm is None or self.event.losses is None:
            _fail("MC events must include explicit storm and loss overrides")
        storm = self.event.storm
        losses = self.event.losses
        if not {"percentages", "depths_mm", "timestep_hours", "calculation_increments"}.issubset(storm):
            _fail("Effective storm must contain its complete hyetograph and horizon")
        percentages = storm["percentages"]
        depths = storm["depths_mm"]
        if not isinstance(percentages, list) or not percentages or not isinstance(depths, list) or not depths:
            _fail("Effective rainfall increments and subarea depths must be nonempty arrays")
        percentages = cast("list[object]", percentages)
        depths = cast("list[object]", depths)
        burst_count = self._validate_rainfall(storm, percentages, depths)
        timestep = _decimal(storm["timestep_hours"], "timestep_hours", positive=True)
        with localcontext(MC_ARR_DECIMAL_CONTEXT):
            # 2/60 and 20/60 hours cannot be represented exactly by Decimal.
            minute_error = abs(timestep * burst_count * 60 - self.duration_min)
        if minute_error > Decimal("1e-12"):
            _fail("Temporal-pattern timestep and duration disagree")
        _int(storm["calculation_increments"], "calculation_increments")
        if cast("int", storm["calculation_increments"]) < len(percentages):
            _fail("Routing horizon must include the full storm")
        burst = _engine_initial_loss(self.loss_policy, self.storm_initial_loss_mm, self.preburst_depth_mm)
        if _decimal(losses.get("initial_loss_mm"), "effective burst IL") != burst:
            _fail("Effective loss must match sampled storm IL and the selected preburst treatment")
        _decimal(losses.get("continuing"), "fixed continuing loss")
        if self.float64_context is not None:
            expected_losses = {
                "initial_loss_mm": str(burst),
                "continuing": str(self.float64_context.continuing_loss),
            }
            if losses != expected_losses:
                _fail("Float64 research loss inputs differ from the exact bound settings")

    def _validate_rainfall(self, storm: Mapping[str, object], percentages: list[object], depths: list[object]) -> int:
        bins = storm.get("preburst_bins", 0)
        if type(bins) is not int or not 0 <= bins < len(percentages):
            _fail("Invalid preburst prefix length")
        expected_bins = (
            self.preburst_cell.prefix_steps_for_grid(self.duration_min, len(percentages) - bins)
            if self.preburst_cell and self.preburst_depth_mm > 0
            else 0
        )
        if bins != expected_bins:
            _fail("Prepared preburst prefix length differs from the selected profile")
        if storm.get("pattern_basis", "percent_of_depth") != (
            "combined_preburst_percent" if bins else "percent_of_depth"
        ):
            _fail("Invalid prepared preburst pattern basis")
        if self.float64_context is not None:
            # Computed prefix tokens are compared against the exact reconstructed
            # values below; only original burst source tokens need Decimal parsing.
            burst_weights, _ = _pattern_weights(percentages[bins:])
            self._validate_float64_rainfall(storm, percentages, depths, burst_weights)
            return len(burst_weights)
        weights, tokens = _pattern_weights(percentages)
        burst_weights = weights[bins:]
        if _sum_precise(burst_weights) != 100:
            _fail("Original pattern percentages must total exactly 100, without renormalisation")
        # Match #136's Decimal-28 increment -> ARF -> sum operation order,
        # independent of the calling application's Decimal context.
        with localcontext(MC_ARR_DECIMAL_CONTEXT):
            total = _burst_total(self.gross_depth_mm, self.arf_factor, burst_weights, tokens, bins)
            if self.preburst_cell is not None:
                depth, expected_weights, total = self.preburst_cell.prepare(self.duration_min, total, burst_weights)
                if self.preburst_depth_mm != depth or expected_weights != weights:
                    _fail("Prepared preburst differs from declared source basis or profile")
        if not _depths_match(depths, total):
            _fail("Every pervious subarea needs gross rainfall multiplied by ARF exactly once")
        return len(burst_weights)

    def _validate_float64_rainfall(
        self,
        storm: Mapping[str, object],
        percentages: list[object],
        depths: list[object],
        burst_weights: tuple[Decimal, ...],
    ) -> None:
        context = self.float64_context
        if context is None:
            _fail("Missing float64 research context")
        context.validate_cell(self.loss_policy, self.preburst_cell)
        expected_keys = {
            "title",
            "timestep_hours",
            "start_increment",
            "calculation_increments",
            "percentages",
            "depths_mm",
        }
        if self.preburst_depth_mm > 0:
            expected_keys.update(("preburst_bins", "pattern_basis"))
        if set(storm) != expected_keys:
            _fail("Float64 research storm contains missing or unqualified override fields")
        step, remainder = divmod(self.duration_min, len(burst_weights))
        if not step or remainder or context.dry_tail_min % step:
            _fail("Float64 research storm requires the exact original grid and dry tail")
        with localcontext(MC_ARR_DECIMAL_CONTEXT):
            timestep = str(Decimal(step) / 60)
        if (
            storm.get("timestep_hours") != timestep
            or type(storm.get("start_increment")) is not int
            or storm["start_increment"] != 0
            or storm.get("calculation_increments") != len(percentages) + context.dry_tail_min // step
        ):
            _fail("Float64 research storm clock or horizon mismatch")
        prepared = context.prepare(
            self.duration_min, self.rainfall_aep_percent, self.gross_depth_mm, burst_weights, self.preburst_cell
        )
        expected = [str(computed_decimal(value)) for value in prepared.preburst_prefix_percentages]
        expected.extend(str(value) for value in burst_weights)
        if (
            percentages != expected
            or depths != [str(computed_decimal(prepared.total_mm))] * context.subarea_count
            or str(self.arf_factor) != str(computed_decimal(prepared.arf_factor))
            or str(self.preburst_depth_mm) != str(computed_decimal(prepared.preburst_depth_mm))
        ):
            _fail("Float64 research effective rainfall differs from exact method reconstruction")
        object.__setattr__(self, "prepared_float64", prepared)

    def research_engineering_event(self) -> ExplicitEvent:
        """Use verified candidate bins, not the represented STM percentages.

        The caller must use the matching prepared catchment and retain the
        verified request identity. This is not a production MC ledger or a
        CMD-compatible execution mode.
        """
        context = self.float64_context
        rainfall = self.prepared_float64
        if context is None or rainfall is None:
            _fail("Direct research engineering event requires reconstructed float64 rainfall")
        timestep, remainder = divmod(self.duration_min, len(rainfall.areal_burst_increments_mm))
        if not timestep or remainder or context.dry_tail_min % timestep:
            _fail("Direct engineering event requires the exact original grid")
        count = (
            len(rainfall.preburst_increments_mm)
            + len(rainfall.areal_burst_increments_mm)
            + context.dry_tail_min // timestep
        )
        initial = float(self.storm_initial_loss_mm)
        continuing = float(context.continuing_loss)
        for source, value in ((self.storm_initial_loss_mm, initial), (context.continuing_loss, continuing)):
            if not math.isfinite(value) or (source != 0 and value < sys.float_info.min):
                _fail("Direct engineering loss outside normal finite binary64 range")
        storm = engineering_storm_from_float64(
            rainfall, timestep_min=timestep, calculation_increments=count, subarea_count=context.subarea_count
        )
        return ExplicitEvent(event_id_for_sample(self.sample_id), storm, Losses(initial, continuing))

    def project_event(self) -> ProjectEvent | PreparedProjectEvent:
        """Return only the actually admitted production representation."""
        context = self.float64_context
        if context is None:
            return self.event
        if not context.production_engineering:
            _fail("Float64 research request is not admitted for MC execution")
        explicit = self.research_engineering_event()
        storm = explicit.storm
        if not isinstance(storm, PreparedRainfallStorm):
            _fail("Missing direct engineering rainfall")
        rainfall = self.prepared_float64
        if rainfall is None:
            _fail("Missing verified float64 result")
        timestep = self.duration_min // len(rainfall.areal_burst_increments_mm)
        return PreparedProjectEvent(
            explicit.event_id,
            context.model_sha256,
            self.computation_digest(),
            timestep,
            storm.calculation_increments,
            storm.subarea_count,
            storm.rainfall_mm,
            explicit.losses.initial_mm,
            explicit.losses.continuing_mm_h,
        )

    def _direct_rainfall_tokens(self) -> list[str]:
        prepared = self.prepared_float64
        if prepared is None:
            _fail("Missing prepared gross rainfall")
        return [repr(value) for value in (*prepared.preburst_increments_mm, *prepared.areal_burst_increments_mm)]

    def clamp_diagnostics(self) -> dict[str, object]:
        with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
            omitted = max(Decimal(0), self.preburst_depth_mm - self.storm_initial_loss_mm)
        return {"floored": omitted > 0, "omitted_depth_above_storm_il_mm": str(omitted)}

    def to_dict(self) -> dict[str, object]:
        # Version 3 records are necessarily Decimal; the constructor refuses
        # any profile that cannot be represented by this wire format.
        return {
            **(
                {
                    "preparation_profile": self.preparation_profile,
                    "preparation_context_sha256": self.float64_context.digest,
                }
                if self.float64_context is not None
                else {}
            ),
            **(
                {"direct_rainfall_mm": self._direct_rainfall_tokens()}
                if self.float64_context is not None and self.float64_context.production_engineering
                else {}
            ),
            **({"arf_policy": self.arf_policy} if self.extended_arf else {}),
            **({"native_draw": self.native_draw.to_dict()} if self.native_draw is not None else {}),
            **(
                {"division_aep_percent": str(self.division_aep_percent)}
                if self.division_aep_percent is not None
                else {}
            ),
            "sample_id": self.sample_id,
            "scenario_id": self.scenario_id,
            "duration_min": self.duration_min,
            "stratum_id": self.stratum_id,
            "stratum_mass": str(self.stratum_mass),
            "stratum_size": self.stratum_size,
            "probability_weight": str(self.probability_weight),
            "original_tp_id": self.original_tp_id,
            "original_tp_order": self.original_tp_order,
            "tp_source_kind": self.tp_source_kind,
            "tp_aep_band": self.tp_aep_band,
            "tp_area_bin": self.tp_area_bin,
            "tp_region": self.tp_region,
            "tp_bin_id": self.tp_bin_id,
            "rainfall_aep_percent": str(self.rainfall_aep_percent),
            "gross_depth_mm": str(self.gross_depth_mm),
            "arf_factor": str(self.arf_factor),
            "storm_initial_loss_mm": str(self.storm_initial_loss_mm),
            "preburst_depth_mm": str(self.preburst_depth_mm),
            "loss_policy": self.loss_policy,
            **(
                {"clamp": self.clamp_diagnostics()}
                if self.preburst_cell and self.loss_policy == "subtract_clamp"
                else {}
            ),
            **({"preburst_cell": self.preburst_cell.to_dict()} if self.preburst_cell else {}),
            "event": {
                "event_id": self.event.event_id,
                "storm": dict(self.event.storm or {}),
                "losses": dict(self.event.losses or {}),
            },
        }

    def computation_digest(self) -> str:
        """Identify exact immutable routed inputs independent of the new plan allocation."""
        payload = self.to_dict()
        payload.pop("stratum_size")
        payload.pop("probability_weight")
        return hashlib.sha256(encode_jsonl_line(payload)).hexdigest()

    def digest(self) -> str:
        """Bind a result to all exact effective inputs, not merely its logical sample ID."""
        return hashlib.sha256(encode_jsonl_line(self.to_dict())).hexdigest()


def _optional_population_mass(raw: object, key: str) -> Decimal | None:
    record = cast("dict[str, object]", raw)
    value = record.get(key)
    return None if value is None else _decimal(value, key)


def _read_allocation(raw: object) -> MCAllocation:
    data = _obj(
        raw,
        {"scenario_id", "duration_min", "stratum_id", "probability_mass", "planned_samples"},
        "original stratum allocation",
    )
    count = data["planned_samples"]
    if type(count) is not int or not 0 <= count <= MAX_EVENTS:
        _fail("Invalid declared original stratum sample allocation")
    return MCAllocation(
        scenario_id=_name(data["scenario_id"], "stratum scenario"),
        duration_min=_int(data["duration_min"], "stratum duration", max_value=10080),
        stratum_id=_name(data["stratum_id"], "stratum ID"),
        probability_mass=_decimal(data["probability_mass"], "stratum mass", positive=True),
        planned_samples=count,
    )


def _read_population(raw: object) -> MCPopulation:
    values = _obj(
        raw,
        {"scenario_id", "duration_min", "modelled_mass", "rare_unmodelled_mass", "frequent_unmodelled_mass"},
        "population",
    )
    return MCPopulation(
        scenario_id=_name(values["scenario_id"], "scenario"),
        duration_min=_int(values["duration_min"], "duration", max_value=10080),
        modelled_mass=_decimal(values["modelled_mass"], "modelled mass", positive=True),
        rare_unmodelled_mass=_optional_population_mass(values, "rare_unmodelled_mass"),
        frequent_unmodelled_mass=_optional_population_mass(values, "frequent_unmodelled_mass"),
    )


def read_header(path: Path, *, allow_research: bool = False) -> MCRequestHeader:
    with path.open("rb") as stream:
        return _header_from_line(stream.readline(MAX_LINE_BYTES + 1), allow_research=allow_research)


def _header_data(raw: bytes, *, allow_research: bool) -> tuple[dict[str, object], MCFloat64Context | None]:
    decoded = parse_jsonl_line(raw)
    if not isinstance(decoded, dict):
        _fail("MC header must be a JSON object")
    data = cast("dict[str, object]", decoded)
    version = data.get("schema_version")
    if (
        data.get("format") != EFFECTIVE_FORMAT
        or type(version) is not int
        or version
        not in {EFFECTIVE_VERSION, RESEARCH_EFFECTIVE_VERSION, ENGINEERING_EFFECTIVE_VERSION, NATIVE_EFFECTIVE_VERSION}
    ):
        _fail("Unknown MC effective-event schema/format")
    keys = {
        "format",
        "schema_version",
        "plan_sha256",
        "policy_id",
        "source_files",
        "populations",
        "event_count",
        "preparation_model_sha256",
        "strata",
        "sample_population_id",
        "parent_plan_sha256",
    }
    if version in (EFFECTIVE_VERSION, NATIVE_EFFECTIVE_VERSION):
        if version == NATIVE_EFFECTIVE_VERSION:
            keys.add("native_sampling")
            if data.get("policy_id") != NATIVE_SAMPLING_POLICY:
                _fail("Native effective schema requires the native sampling policy")
        return _obj(data, keys, "MC header"), None
    if version == RESEARCH_EFFECTIVE_VERSION and not allow_research:
        _fail("float64/1 research request is not admitted for MC execution")
    keys.update(("preparation_profile", "preparation_context"))
    data = _obj(data, keys, "MC research header")
    if data["preparation_profile"] != FLOAT64_PREPARATION:
        _fail("Unknown or mismatched research preparation profile")
    return data, MCFloat64Context.from_dict(
        data["preparation_context"], production_engineering=version == ENGINEERING_EFFECTIVE_VERSION
    )


def _header_from_line(raw: bytes, *, allow_research: bool = False) -> MCRequestHeader:
    data, context = _header_data(raw, allow_research=allow_research)
    sources_raw = data["source_files"]
    populations_raw = data["populations"]
    strata_raw = data["strata"]
    if not isinstance(sources_raw, list) or not isinstance(populations_raw, list) or not isinstance(strata_raw, list):
        _fail("MC header sources, populations and strata must be arrays")
    sources = tuple(
        SourceFile(
            cast("str", _obj(item, {"path", "sha256"}, "source file")["path"]),
            _sha(_obj(item, {"path", "sha256"}, "source file")["sha256"], "source sha256"),
        )
        for item in cast("list[object]", sources_raw)
    )
    populations = tuple(_read_population(item) for item in cast("list[object]", populations_raw))
    allocations = tuple(_read_allocation(item) for item in cast("list[object]", strata_raw))
    return MCRequestHeader(
        plan_sha256=_sha(data["plan_sha256"], "plan hash"),
        policy_id=_name(data["policy_id"], "policy_id"),
        source_files=sources,
        populations=populations,
        event_count=_int(data["event_count"], "event count"),
        preparation_model_sha256=_sha(data["preparation_model_sha256"], "preparation model hash"),
        strata=allocations,
        sample_population_id=(
            None if data["sample_population_id"] is None else _sha(data["sample_population_id"], "population hash")
        ),
        parent_plan_sha256=(
            None if data["parent_plan_sha256"] is None else _sha(data["parent_plan_sha256"], "parent hash")
        ),
        preparation_profile=DECIMAL_PREPARATION if context is None else FLOAT64_PREPARATION,
        float64_context=context,
        native_sampling=_read_native_context(data["native_sampling"]) if "native_sampling" in data else None,
    )


def _read_native_context(raw: object) -> NativeSamplingContext:
    try:
        return NativeSamplingContext.from_dict(raw)
    except (TypeError, ValueError) as exc:
        raise MCInputError(str(exc)) from exc


def _float64_record_keys(context: MCFloat64Context) -> set[str]:
    keys = {"preparation_profile", "preparation_context_sha256"}
    if context.production_engineering:
        keys.add("direct_rainfall_mm")
    return keys


def _effective_record_data(
    raw: object, context: MCFloat64Context | None, *, extended_arf: bool, division: bool, native: bool
) -> dict[str, object]:
    keys = {
        "sample_id",
        "scenario_id",
        "duration_min",
        "stratum_id",
        "stratum_mass",
        "stratum_size",
        "probability_weight",
        "original_tp_id",
        "original_tp_order",
        "tp_source_kind",
        "tp_aep_band",
        "tp_area_bin",
        "tp_region",
        "tp_bin_id",
        "rainfall_aep_percent",
        "gross_depth_mm",
        "arf_factor",
        "storm_initial_loss_mm",
        "preburst_depth_mm",
        "loss_policy",
        "event",
    }
    if isinstance(raw, dict):
        keys.update({"preburst_cell", "clamp"} & cast("dict[str, object]", raw).keys())
    if context is not None:
        keys.update(_float64_record_keys(context))
    if extended_arf:
        keys.add("arf_policy")
    if division:
        keys.add("division_aep_percent")
    if native:
        keys.add("native_draw")
    item = _obj(cast("object", raw), keys, "effective MC event")
    if extended_arf and item["arf_policy"] != (CMD_DIVISION_ARF_POLICY if division else EXTENDED_MC_ARF_POLICY):
        _fail("Extended effective event requires the exact ARF policy identity")
    return item


def _event_from_dict(
    raw: object,
    context: MCFloat64Context | None = None,
    *,
    extended_arf: bool = False,
    division: bool = False,
    native: bool = False,
) -> EffectiveMCEvent:
    item = _effective_record_data(raw, context, extended_arf=extended_arf, division=division, native=native)
    if context is not None and (
        item["preparation_profile"] != FLOAT64_PREPARATION or item["preparation_context_sha256"] != context.digest
    ):
        _fail("Float64 research record preparation identity mismatch")
    event = _obj(item["event"], {"event_id", "storm", "losses"}, "project event")
    storm = event["storm"]
    losses = event["losses"]
    if not isinstance(storm, dict) or not isinstance(losses, dict):
        _fail("MC project storm and losses must be JSON objects")
    policy = item["loss_policy"]
    if policy not in {"none", "subtract_reject", "subtract_clamp", "complete_storm"}:
        _fail("Unknown effective event loss policy")
    if not isinstance(item["original_tp_id"], str):
        _fail("Temporal pattern source ID must be text")
    cell = None
    if "preburst_cell" in item:
        cell = (
            MCPreburstCell.from_dict(item["preburst_cell"])
            if context is None
            else context.decode_cell(item["preburst_cell"])
        )
    record = EffectiveMCEvent(
        preparation_profile=DECIMAL_PREPARATION if context is None else FLOAT64_PREPARATION,
        float64_context=context,
        extended_arf=extended_arf,
        native_draw=NativeSampleDraw.from_dict(item["native_draw"]) if native else None,
        division_aep_percent=_decimal(item["division_aep_percent"], "division boundary") if division else None,
        sample_id=_name(item["sample_id"], "sample_id"),
        scenario_id=_name(item["scenario_id"], "scenario_id"),
        duration_min=_int(item["duration_min"], "duration_min", max_value=10080),
        stratum_id=_name(item["stratum_id"], "stratum_id"),
        stratum_mass=_decimal(item["stratum_mass"], "stratum mass", positive=True),
        stratum_size=_int(item["stratum_size"], "stratum size"),
        probability_weight=_decimal(item["probability_weight"], "sample weight", positive=True),
        original_tp_id=item["original_tp_id"],
        original_tp_order=_int(item["original_tp_order"], "TP source order"),
        tp_source_kind=cast("str | None", item["tp_source_kind"]),
        tp_aep_band=cast("str | None", item["tp_aep_band"]),
        tp_area_bin=cast("str | None", item["tp_area_bin"]),
        tp_region=cast("str | None", item["tp_region"]),
        tp_bin_id=cast("str | None", item["tp_bin_id"]),
        rainfall_aep_percent=_decimal(item["rainfall_aep_percent"], "AEP", positive=True),
        gross_depth_mm=_decimal(item["gross_depth_mm"], "gross depth"),
        arf_factor=_decimal(item["arf_factor"], "ARF"),
        storm_initial_loss_mm=_decimal(item["storm_initial_loss_mm"], "storm IL"),
        preburst_depth_mm=_decimal(item["preburst_depth_mm"], "preburst depth"),
        loss_policy=cast("LossPolicy", policy),
        preburst_cell=cell,
        event=ProjectEvent(
            event_id=_id(event["event_id"], "event_id"),
            storm=cast("Mapping[str, object]", storm),
            losses=cast("Mapping[str, object]", losses),
        ),
    )
    if item.get("clamp") != (
        record.clamp_diagnostics() if record.preburst_cell and policy == "subtract_clamp" else None
    ):
        _fail("Clamped event diagnostics differ from the sampled loss and preburst")
    if context is not None and record.to_dict() != item:
        _fail("Float64 research effective record is not canonical")
    return record


def iter_effective_events(
    path: Path,
    *,
    update_digest: Callable[[bytes], None] | None = None,
    expected_header: MCRequestHeader | None = None,
    allow_research: bool = False,
) -> Generator[EffectiveMCEvent, None, None]:
    """Stream records and optionally bind the exact bytes consumed, including the header."""
    with path.open("rb") as stream:
        first = stream.readline(MAX_LINE_BYTES + 1)
        if not first:
            _fail("Empty effective-event request")
        actual_header = _header_from_line(first, allow_research=allow_research)
        if expected_header is not None and actual_header != expected_header:
            _fail("MC effective request header changed during streaming")
        if update_digest is not None:
            update_digest(first)
        for ordinal, raw in enumerate(iter(lambda: stream.readline(MAX_LINE_BYTES + 1), b""), start=1):
            if not raw or len(raw) > MAX_LINE_BYTES:
                _fail(f"Effective record {ordinal} exceeds 64 KiB")
            if update_digest is not None:
                update_digest(raw)
            yield _event_from_dict(
                parse_jsonl_line(raw),
                actual_header.float64_context,
                extended_arf=actual_header.policy_id
                in (CMD_DIVISION_ARF_POLICY, EXTENDED_MC_ARF_POLICY, NATIVE_SAMPLING_POLICY),
                division=actual_header.policy_id in (CMD_DIVISION_ARF_POLICY, NATIVE_SAMPLING_POLICY),
                native=actual_header.native_sampling is not None,
            )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_contained_mc_source(candidate: Path, directory: Path) -> bool:
    """Require a real file physically within the request directory; do not follow leaf links."""
    if candidate.is_symlink() or not candidate.is_file():
        return False
    try:
        return candidate.resolve(strict=True).is_relative_to(directory.resolve(strict=True))
    except (OSError, RuntimeError):
        return False


def _validate_effective_policy(
    header: MCRequestHeader, record: EffectiveMCEvent, division_edge: Decimal | None
) -> None:
    """Bind the arithmetic and prevent an unreviewed clamp using the adopted v1 policy."""
    if record.division_aep_percent != division_edge:
        _fail("Recorded division ARF boundary differs from the declared allocation")
    if record.preparation_profile != header.preparation_profile:
        _fail("MC effective event preparation profile differs from its request")
    if (record.native_draw is not None) != (header.native_sampling is not None):
        _fail("Native effective draw provenance differs from its request")
    arf_policy = CMD_DIVISION_ARF_POLICY if header.native_sampling is not None else header.policy_id
    if record.extended_arf != (arf_policy in (EXTENDED_MC_ARF_POLICY, CMD_DIVISION_ARF_POLICY)) or (
        record.extended_arf and record.arf_policy != arf_policy
    ):
        _fail("MC effective event ARF policy differs from its request")
    if record.float64_context != header.float64_context:
        _fail("Float64 research context differs from its request")
    if (record.preburst_cell is not None) != (header.policy_id == CONDITIONAL_PREBURST_POLICY):
        _fail("Conditional fixed-preburst events require their distinct preparation policy")
    if record.preburst_cell and not any(s.sha256 == record.preburst_cell.source_sha256 for s in header.source_files):
        _fail("Conditional preburst source is absent from the request")
    if header.policy_id == "monte-carlo-statistics/1" and record.loss_policy == "subtract_clamp":
        _fail("Experimental preburst clamp requires a different explicit statistical policy ID")


def _check_record_allocations(
    header: MCRequestHeader,
    actual: dict[tuple[str, int, str], tuple[Decimal, int, int]],
    target: dict[tuple[str, int], Decimal],
) -> None:
    if header.strata:
        declared = {(a.scenario_id, a.duration_min, a.stratum_id): a for a in header.strata}
        if set(actual) - set(declared):
            _fail("Effective event refers to a stratum absent from the original sample plan")
        for key, allocation in declared.items():
            mass, size, seen_count = actual.get(key, (allocation.probability_mass, allocation.planned_samples, 0))
            if (mass, size, seen_count) != (
                allocation.probability_mass,
                allocation.planned_samples,
                allocation.planned_samples,
            ):
                _fail("Original planned stratum is missing, reweighted or incompletely materialised")
    else:
        sums: dict[tuple[str, int], Decimal] = defaultdict(Decimal)
        for (scenario, duration, _), (mass, size, seen_count) in actual.items():
            if size != seen_count:
                _fail("Missing or excessive event members for a declared stratum")
            sums[(scenario, duration)] = _sum_precise((sums[(scenario, duration)], mass))
        if sums != target:
            _fail("A scenario/duration population omits probability strata or exceeds declared modelled mass")


def _validate_native_request_allocations(header: MCRequestHeader, ifd: dict[str, object]) -> None:
    planned = native_rainfall_divisions(ifd, len(header.strata), header.strata[0].planned_samples)
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        lo = Decimal(cast("str", planned[0]["aep_lower"]))
        hi = Decimal(cast("str", planned[-1]["aep_upper"]))
        population = header.populations[0]
        if population.rare_unmodelled_mass != lo or population.frequent_unmodelled_mass != 1 - hi:
            _fail("Native request finite sampling support differs from its labelled source anchors")
    for actual, expected in zip(header.strata, planned, strict=True):
        if (
            actual.stratum_id != expected["id"]
            or actual.probability_mass != Decimal(cast("str", expected["probability_mass"]))
            or actual.planned_samples != expected["count"]
        ):
            _fail("Native request allocation differs from the finite source-centred divisions")


def _request_patterns(path: Path, header: MCRequestHeader) -> PatternSet | None:
    if header.native_sampling is not None:
        digest = header.native_sampling.tp_source_sha256
        source_files = {source.sha256: source.path for source in header.source_files}
        ifd_hash = header.native_sampling.ifd_source_sha256
        duration = header.populations[0].duration_min
        source = read_bom_ifd_csv(path.absolute().parent / source_files[ifd_hash])
        ifd = native_ifd_from_bom(source, duration)
        if source.sha256 != ifd_hash or native_ifd_anchor_tokens(ifd) != header.native_sampling.ifd_anchors:
            _fail("Native IFD anchors differ from the authenticated source depths and probabilities")
        _validate_native_request_allocations(header, ifd)
        matching = source_files[digest]
        patterns = read_pattern_file(path.absolute().parent / matching, kind="areal")
        if patterns.source_sha256 != digest:
            _fail("Native temporal-pattern source changed during request verification")
        return patterns
    context = header.float64_context
    if context is None:
        return None
    source = next(item for item in header.source_files if item.sha256 == context.pattern_source_sha256)
    patterns = read_pattern_file(
        path.absolute().parent / source.path, kind="point" if context.area_km2 < 75 else "areal"
    )
    if patterns.source_sha256 != context.pattern_source_sha256:
        _fail("Float64 research TP source changed during parsing")
    return patterns


def _validate_research_pattern(patterns: PatternSet | None, record: EffectiveMCEvent) -> None:
    if patterns is None:
        return
    context = record.float64_context
    if context is None:
        _fail("Missing float64 research record context")
    if not 1 <= record.original_tp_order <= len(patterns.patterns):
        _fail("Float64 research TP ordinal is absent from the original source")
    pattern = patterns.patterns[record.original_tp_order - 1]
    if (
        record.original_tp_id,
        record.duration_min,
        record.tp_source_kind,
        record.tp_region,
        record.tp_aep_band,
        record.tp_area_bin,
    ) != (
        pattern.event_id,
        pattern.duration_min,
        patterns.kind,
        pattern.region,
        pattern.aep_band,
        pattern.area_bin,
    ):
        _fail("Float64 research TP source identity mismatch")
    _validate_tp_area_bin(patterns.kind, pattern.area_bin, context.area_km2)
    _validate_tp_source_aep_band(pattern.aep_band, record.tp_bin_id)
    storm = record.event.storm
    if storm is None:
        _fail("Missing float64 research storm")
    bins = cast("int", storm.get("preburst_bins", 0))
    if cast("list[object]", storm["percentages"])[bins:] != [str(value) for value in pattern.increments_percent]:
        _fail("Float64 research original TP tokens differ from the source ordinal")
    with localcontext(MC_ARR_DECIMAL_CONTEXT):
        expected_step = str(Decimal(pattern.timestep_min) / 60)
    if storm["timestep_hours"] != expected_step:
        _fail("Float64 research original TP clock mismatch")


def _declared_division_edges(header: MCRequestHeader) -> dict[tuple[str, int, str], Decimal]:
    """Reconstruct ordered division edges from the original allocation, including unsampled cells."""
    edges: dict[tuple[str, int, str], Decimal] = {}
    if header.policy_id in (CMD_DIVISION_ARF_POLICY, NATIVE_SAMPLING_POLICY):
        probabilities = {(p.scenario_id, p.duration_min): p.rare_unmodelled_mass for p in header.populations}
        with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
            for cell in header.strata:
                key = (cell.scenario_id, cell.duration_min)
                lower = probabilities.get(key)
                if lower is None:
                    _fail("Division ARF requires the declared rare probability boundary")
                upper = lower + cell.probability_mass
                probabilities[key] = upper
                edges[(*key, cell.stratum_id)] = upper * 100
    return edges


def iter_validated_effective_events(
    path: Path,
    header: MCRequestHeader,
    *,
    update_digest: Callable[[bytes], None] | None = None,
    validate_record: Callable[[EffectiveMCEvent], None] | None = None,
    allow_research: bool = False,
) -> Generator[EffectiveMCEvent, None, None]:
    """Stream validated records; exhaust to check every planned allocation and count."""
    require_mc_preparation(
        header.preparation_profile,
        allow_research=allow_research,
        production_engineering=header.production_engineering,
    )
    directory = path.absolute().parent
    for source in header.source_files:
        candidate = directory / source.path
        if not is_contained_mc_source(candidate, directory) or sha256_file(candidate) != source.sha256:
            _fail(f"MC source is missing, modified, a symlink or outside request directory: {source.path}")
    events = iter_effective_events(
        path, update_digest=update_digest, expected_header=header, allow_research=allow_research
    )
    with closing(events):
        yield from validate_mc_stream(
            header, events, patterns=_request_patterns(path, header), validate_record=validate_record
        )


@dataclass(frozen=True, slots=True)
class _NativeRequestChecks:
    context: NativeSamplingContext
    factors: dict[Decimal, Decimal]
    members: tuple[tuple[int, Pattern], ...]

    @classmethod
    def prepare(
        cls,
        context: NativeSamplingContext,
        duration: int,
        edges: Iterable[Decimal],
        patterns: PatternSet | None,
    ) -> _NativeRequestChecks:
        coefficients = context.arf.coefficients or published_coefficients(context.arf.region)
        prepared = PreparedARR2019ARF(context.area_km2, duration, coefficients, MC_ARR_DECIMAL_CONTEXT)
        factors = {edge: context.arf.calculate(prepared, edge).factor for edge in edges}
        members = ()
        if patterns is not None:
            # Only the returned members are needed here. Overall AEP support is checked separately.
            pool = native_areal_tp_bin(patterns, duration, context.tp_pool_area_km2, Decimal(0), Decimal(1))
            choices = cast("list[dict[str, object]]", pool["choices"])
            orders = (cast("int", choice["source_order"]) for choice in choices)
            members = tuple((order, patterns.patterns[order - 1]) for order in orders)
        return cls(context, factors, members)

    def validate(self, record: EffectiveMCEvent) -> None:
        draw = record.native_draw
        edge = record.division_aep_percent
        if draw is None or edge is None or record.arf_factor != self.factors.get(edge):
            _fail("Native event factor differs from its explicit division ARF settings")
        with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
            initial_loss = draw.loss_factor * self.context.configured_il_mm
        losses = record.event.losses
        if (
            (not self.context.stochastic_il and draw.loss_factor != 1)
            or initial_loss != record.storm_initial_loss_mm
            or losses is None
            or _decimal(losses.get("continuing"), "fixed native CL") != self.context.continuing_loss_mm_h
        ):
            _fail("Native effective losses differ from the configured IL/CL and sampled factor")
        if (
            record.tp_source_kind != "areal"
            or record.tp_bin_id != "areal"
            or record.tp_aep_band is not None
            or record.tp_area_bin != format(self.context.tp_pool_area_km2, ".0f")
        ):
            _fail("Native event temporal pattern differs from the declared unbanded areal pool")
        if self.members:
            self._validate_pattern(record, draw.pool_rank)

    def _validate_pattern(self, record: EffectiveMCEvent, rank: int) -> None:
        if not 1 <= rank <= len(self.members):
            _fail("Native temporal-pattern rank lies outside the verified source pool")
        order, member = self.members[rank - 1]
        storm = record.event.storm
        if (
            order != record.original_tp_order
            or member.event_id != record.original_tp_id
            or member.region != record.tp_region
            or storm is None
            or storm.get("percentages") != [str(step) for step in member.increments_percent]
        ):
            _fail("Native event differs from its ranked original temporal-pattern source row")


def validate_mc_stream(
    header: MCRequestHeader,
    events: Iterable[EffectiveMCEvent],
    *,
    patterns: PatternSet | None = None,
    validate_record: Callable[[EffectiveMCEvent], None] | None = None,
) -> Generator[EffectiveMCEvent, None, None]:
    """Check every event identity, policy and allocation against its header while streaming."""
    division_edges = _declared_division_edges(header)
    native = (
        None
        if header.native_sampling is None
        else _NativeRequestChecks.prepare(
            header.native_sampling,
            header.populations[0].duration_min,
            division_edges.values(),
            patterns,
        )
    )
    target = {(p.scenario_id, p.duration_min): p.modelled_mass for p in header.populations}
    strata: dict[tuple[str, int, str], tuple[Decimal, int, int]] = {}
    seen: set[str] = set()
    fixed_preburst: tuple[MCPreburstCell, LossPolicy] | None = None
    count = 0
    for record in events:
        count += 1
        key = (record.scenario_id, record.duration_min, record.stratum_id)
        _validate_effective_policy(header, record, division_edges.get(key))
        if native is None:
            _validate_research_pattern(patterns, record)
        else:
            native.validate(record)
        if record.preburst_cell is not None:
            specification = (record.preburst_cell, record.loss_policy)
            if fixed_preburst is not None and fixed_preburst != specification:
                _fail("Conditional request mixes preburst cells or treatments")
            fixed_preburst = specification
        if validate_record is not None:
            validate_record(record)
        if record.sample_id in seen or (record.scenario_id, record.duration_min) not in target:
            _fail("Duplicate sample ID or an undeclared scenario/duration")
        seen.add(record.sample_id)
        mass, size, actual = strata.get(key, (record.stratum_mass, record.stratum_size, 0))
        if (mass, size) != (record.stratum_mass, record.stratum_size):
            _fail("Inconsistent stratum probability mass/allocation within a plan")
        strata[key] = (mass, size, actual + 1)
        yield record
    if count != header.event_count:
        _fail("Effective event count differs from the immutable request header")
    _check_record_allocations(header, strata, target)


def validate_effective_request(
    path: Path, *, validate_record: Callable[[EffectiveMCEvent], None] | None = None, allow_research: bool = False
) -> tuple[MCRequestHeader, str]:
    """Validate full population mass/counts and source hashes without loading routed Q."""
    header = read_header(path, allow_research=allow_research)
    digest = hashlib.sha256()
    for _ in iter_validated_effective_events(
        path, header, update_digest=digest.update, validate_record=validate_record, allow_research=allow_research
    ):
        pass
    return header, digest.hexdigest()


def write_effective_request(
    path: Path, header: MCRequestHeader, records: Iterable[EffectiveMCEvent], *, allow_research: bool = False
) -> None:
    """Exclusive-create a streaming request; no stochastic draws occur here."""
    require_mc_preparation(
        header.preparation_profile,
        allow_research=allow_research,
        production_engineering=header.production_engineering,
    )
    created = False
    try:
        with path.open("xb") as stream:
            created = True
            stream.write(encode_jsonl_line(header.to_dict()))
            count = 0
            for item in records:
                count += 1
                if count > header.event_count:
                    _fail("Too many explicit events for header")
                encoded = encode_jsonl_line(item.to_dict())
                if len(encoded) > MAX_LINE_BYTES:
                    _fail("Oversized explicit MC event")
                stream.write(encoded)
            if count != header.event_count:
                _fail("Missing explicit events for header")
        validate_effective_request(path, allow_research=allow_research)
    except (OSError, ValueError, ArithmeticError):
        if created:
            path.unlink(missing_ok=True)
        raise


def _validate_tp_source_id(actual_id: str, expected_id: str | None) -> None:
    if expected_id is not None and actual_id != expected_id:
        _fail("Selected temporal-pattern EventID differs from its source ordinal")


def _validate_tp_area_bin(kind: str, area_bin: str | None, area_km2: Decimal) -> None:
    """Use the same published ARR2019 area selection as the deterministic ensemble."""
    if kind == "areal" and area_bin != arr2019_area_bin(area_km2):
        _fail("Selected areal temporal-pattern area bin does not match catchment area")


def _validate_tp_source_aep_band(source_band: str | None, conditional_bin_id: str | None) -> None:
    """A source-labelled frequency category must match B's approved conditional bin."""
    if source_band is not None and conditional_bin_id is not None and source_band != conditional_bin_id:
        _fail("Selected temporal-pattern source AEP category differs from approved conditional bin")


def _selected_preburst_cell(
    duration: int,
    preburst_selection: PreburstLossSelection | None,
    preburst_depth_mm: Decimal,
    preburst_policy: LossPolicy,
    preburst_ratio_basis: bool,
    preburst_profile: PreburstProfile | None,
    native_pattern: RORBwinPreburstPattern | None = None,
) -> MCPreburstCell | None:
    cell = None
    if preburst_selection is not None:
        sel = preburst_selection
        if (
            sel.duration_min != duration
            or sel.depth_basis != "as_exported_depth"
            or sel.method != "explicit_preburst"
            or preburst_depth_mm != 0
            or preburst_policy == "none"
        ):
            _fail("Expected one unadjusted source preburst cell for the selected duration")
        cell = MCPreburstCell(
            sel.source_sha256,
            sel.aep_percent,
            sel.preburst_percentile,
            sel.source_preburst_depth_mm,
            sel.preburst_ratio,
            preburst_ratio_basis,
            preburst_profile,
            native_pattern,
        )
    elif preburst_profile is not None or preburst_ratio_basis or native_pattern is not None:
        _fail("Preburst timing or ratio basis requires a source cell")
    return cell


def _validate_materialisation_model(model: RunModel) -> None:
    if (
        model.parameters.num_isa != 1
        or model.parameters.loss_model != 1
        or len(model.parameters.losses) != 1
        or model.parameters.num_bursts != 1
        or len(model.storm.subarea_ids) != len(model.catchment.subareas)
        or any(area.impervious_fraction != 0 for area in model.catchment.subareas)
        or model.storm.preburst_bins
        or model.storm.pattern_basis != "percent_of_depth"
    ):
        _fail("MC materialisation requires one pervious ISA/burst/pluviograph with IL/CL")


def build_mc_float64_context(
    model: RunModel,
    *,
    pattern_source_sha256: str,
    bom_source_sha256: str,
    arf_region: str,
    dry_tail_min: int,
    preburst_policy: LossPolicy,
    preburst_selection: PreburstLossSelection | None,
    preburst_ratio_basis: bool,
    preburst_profile: PreburstProfile | None,
    preburst_depth_mm: Decimal = Decimal(0),
    production_engineering: bool = False,
    extended_arf: bool = False,
) -> MCFloat64Context:
    """Bind one research context before materialising any selected draw."""
    _validate_materialisation_model(model)
    if preburst_depth_mm != 0:
        _fail("Float64 research requires an explicit preburst source cell, not a direct depth")
    cell = _selected_preburst_cell(
        0 if preburst_selection is None else preburst_selection.duration_min,
        preburst_selection,
        preburst_depth_mm,
        preburst_policy,
        preburst_ratio_basis,
        preburst_profile,
    )
    if cell is not None and cell.profile is None:
        _fail("Float64 research requires a declared complete-storm preburst profile")
    return MCFloat64Context(
        _sum_precise(area.area_km2 for area in model.catchment.subareas),
        arf_region,
        preparation_model_sha256(model),
        bom_source_sha256,
        pattern_source_sha256,
        model.parameters.losses[0].continuing,
        len(model.storm.subarea_ids),
        dry_tail_min,
        preburst_policy,
        _cell_digest(cell),
        production_engineering=production_engineering,
        extended_arf=extended_arf,
    )


# Cache only the first selected source ordinals, not whole-event or AEP results.
# At most 128 * MAX_PATTERN_INCREMENTS clock integers plus small metadata are retained.
_MAX_PREPARED_PATTERNS = 128


@dataclass(frozen=True, slots=True)
class FixedARRCell:
    """An explicitly invariant duration and exact AEP token, not a sampled-AEP cache."""

    duration_min: int
    aep_percent: Decimal

    def __post_init__(self) -> None:
        _int(self.duration_min, "fixed duration", max_value=10080)
        if self.duration_min < 30 or not self.aep_percent.is_finite() or not 1 <= self.aep_percent <= 50:
            _fail("Fixed cell requires standard ARR duration and AEP")


def _same_arr_context(left: Context, right: Context) -> bool:
    """Compare arithmetic settings; sticky flags do not alter the calculation."""
    left_settings = (left.prec, left.rounding, left.Emin, left.Emax, left.capitals, left.clamp)
    right_settings = (right.prec, right.rounding, right.Emin, right.Emax, right.capitals, right.clamp)
    return left_settings == right_settings and dict(left.traps) == dict(right.traps)


@dataclass(frozen=True, slots=True)
class _PreparedPattern:
    pattern: Pattern
    timestep_hours: str
    end_times_min: tuple[int, ...]
    dry_tail_steps: int
    preburst_cell: MCPreburstCell | None
    arf: PreparedARR2019ARF | None


@dataclass(frozen=True, slots=True)
class PreparedARRMaterialiser:
    """Internal request-local reuse of fixed, immutable ARR materialisation inputs.

    Each instance holds the exact model and ordered PatternSet, including the
    source bytes/hash, and all fixed preparation settings. Ordinal metadata is
    never shared across instances. The caller still validates the persisted
    request independently. Only an explicitly declared fixed cell may reuse
    one full ARF result; varying AEPs always evaluate their actual factor.
    """

    model: RunModel
    pattern_set: PatternSet
    bom_source_sha256: str
    arf_region: str
    dry_tail_min: int
    preburst_depth_mm: Decimal
    preburst_policy: LossPolicy
    preburst_selection: PreburstLossSelection | None = None
    preburst_ratio_basis: bool = False
    preburst_profile: PreburstProfile | None = None
    preparation_profile: PreparationProfile = field(default=DECIMAL_PREPARATION, kw_only=True)
    rorbwin_default_zone: GSAMZone | None = field(default=None, kw_only=True)
    fixed_cell: FixedARRCell | None = field(default=None, kw_only=True)
    allow_research: bool = field(default=False, kw_only=True)
    production_engineering: bool = field(default=False, kw_only=True)
    extended_arf: bool = field(default=False, kw_only=True)
    native_sampling: NativeSamplingContext | None = field(default=None, kw_only=True)
    float64_context: MCFloat64Context | None = field(init=False, default=None, repr=False, compare=False)
    _fixed_context: Context | None = field(init=False, repr=False, compare=False, default=None)
    _fixed_arf: ARFResult | None = field(init=False, repr=False, compare=False, default=None)
    _area: Decimal = field(init=False, repr=False)
    _coefficients: ARFCoefficients = field(init=False, repr=False)
    _native_factors: dict[Decimal, ARFResult] = field(
        default_factory=dict[Decimal, ARFResult], init=False, repr=False, compare=False
    )
    _patterns: dict[int, _PreparedPattern] = field(
        default_factory=dict[int, _PreparedPattern], init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        require_mc_preparation(
            self.preparation_profile,
            allow_research=self.allow_research,
            production_engineering=self.production_engineering,
        )
        model = self.model
        dry_tail_min = self.dry_tail_min
        bom_source_sha256 = self.bom_source_sha256
        _validate_materialisation_model(model)
        if self.extended_arf and (self.preburst_policy != "none" or self.fixed_cell is not None):
            _fail("Extended MC ARF requires no preburst and varying rainfall probabilities")
        if type(dry_tail_min) is not int or dry_tail_min < 0:
            _fail("dry_tail_min must be a nonnegative whole number")
        _sha(bom_source_sha256, "BoM input SHA-256")
        object.__setattr__(self, "_area", _sum_precise(a.area_km2 for a in model.catchment.subareas))
        native = self.native_sampling
        coefficients = native.arf.coefficients if native is not None else None
        object.__setattr__(self, "_coefficients", coefficients or published_coefficients(self.arf_region))
        if self.fixed_cell is not None:
            object.__setattr__(self, "_fixed_context", MC_ARR_DECIMAL_CONTEXT.copy())
        if self.rorbwin_default_zone is not None and (
            self.preparation_profile != DECIMAL_PREPARATION or self.preburst_policy != "complete_storm"
        ):
            _fail("RORBwin default preburst requires Decimal written complete storm")
        if self.preparation_profile == FLOAT64_PREPARATION:
            self._bind_float64_context()

    def _bind_float64_context(self) -> None:
        if self.fixed_cell is not None:
            _fail("Float64 research fixed-cell factor reuse is not yet admitted")
        context = build_mc_float64_context(
            self.model,
            pattern_source_sha256=self.pattern_set.source_sha256,
            bom_source_sha256=self.bom_source_sha256,
            arf_region=self.arf_region,
            dry_tail_min=self.dry_tail_min,
            preburst_policy=self.preburst_policy,
            preburst_selection=self.preburst_selection,
            preburst_ratio_basis=self.preburst_ratio_basis,
            preburst_profile=self.preburst_profile,
            preburst_depth_mm=self.preburst_depth_mm,
            production_engineering=self.production_engineering,
            extended_arf=self.extended_arf,
        )
        object.__setattr__(self, "float64_context", context)

    def _fixed_factor(self, prepared: _PreparedPattern, aep_percent: Decimal, cell: FixedARRCell) -> ARFResult:
        if prepared.pattern.duration_min != cell.duration_min or aep_percent.as_tuple() != cell.aep_percent.as_tuple():
            _fail("Draw differs from the explicitly declared fixed ARR cell")
        factor = self._fixed_arf
        if factor is None:
            # Keep the original first valid source/gross admission before evaluation.
            if prepared.arf is None:
                _fail("Missing Decimal ARF preparation for fixed cell")
            factor = prepared.arf.calculate(aep_percent)
            object.__setattr__(self, "_fixed_arf", factor)
        return factor

    def _pattern_for(
        self, source_order: int, expected_original_tp_id: str | None, tp_bin_id: str | None
    ) -> _PreparedPattern:
        if source_order <= 0 or source_order > len(self.pattern_set.patterns):
            _fail("TP source ordinal is missing from the original pattern file")
        pattern = self.pattern_set.patterns[source_order - 1]
        _validate_tp_source_id(pattern.event_id, expected_original_tp_id)
        cached = self._patterns.get(source_order)
        if cached is not None:
            _validate_tp_source_aep_band(pattern.aep_band, tp_bin_id)
            return cached
        if self.native_sampling is None and self.pattern_set.kind != ("point" if self._area < 75 else "areal"):
            _fail(
                "MC project restriction requires point TP below 75 km2 and areal TP above; stricter than native advice"
            )
        if self.native_sampling is None:
            _validate_tp_area_bin(self.pattern_set.kind, pattern.area_bin, self._area)
        elif pattern.area_bin != f"{self.native_sampling.tp_pool_area_km2:f}":
            _fail("Selected temporal pattern differs from the explicitly selected areal pool")
        _validate_tp_source_aep_band(pattern.aep_band, tp_bin_id)
        if pattern.duration_min % pattern.timestep_min or self.dry_tail_min % pattern.timestep_min:
            _fail("Storm duration and dry tail must divide exactly by the source TP timestep")
        if _sum_precise(pattern.increments_percent) != 100:
            _fail("MC requires exact original 100% TP increments")
        with localcontext(MC_ARR_DECIMAL_CONTEXT):
            prepared = _PreparedPattern(
                pattern,
                str(Decimal(pattern.timestep_min) / 60),
                tuple(range(pattern.timestep_min, pattern.duration_min + 1, pattern.timestep_min)),
                self.dry_tail_min // pattern.timestep_min,
                _selected_preburst_cell(
                    pattern.duration_min,
                    self.preburst_selection,
                    self.preburst_depth_mm,
                    self.preburst_policy,
                    self.preburst_ratio_basis,
                    self.preburst_profile,
                    select_rorbwin_preburst_pattern(pattern.duration_min, self._area, self.rorbwin_default_zone)
                    if self.rorbwin_default_zone is not None
                    else None,
                ),
                PreparedARR2019ARF(self._area, pattern.duration_min, self._coefficients, MC_ARR_DECIMAL_CONTEXT)
                if self.float64_context is None
                else None,
            )
        if len(self._patterns) < _MAX_PREPARED_PATTERNS:
            self._patterns[source_order] = prepared
        return prepared

    def _decimal_arf(
        self, prepared: _PreparedPattern, aep_percent: Decimal, division_aep_percent: Decimal | None
    ) -> ARFResult:
        if prepared.arf is None:
            _fail("Missing Decimal ARF preparation")
        if self.fixed_cell is not None:
            return self._fixed_factor(prepared, aep_percent, self.fixed_cell)
        if not self.extended_arf:
            return prepared.arf.calculate(aep_percent)
        if division_aep_percent is not None:
            if self.native_sampling is None:
                result = prepared.arf.calculate(
                    division_aep_percent, allow_rare_aep_extension=True, division_boundary=True
                )
            else:
                result = self._native_factors.get(division_aep_percent)
                if result is None:
                    result = self.native_sampling.arf.calculate(prepared.arf, division_aep_percent)
                    self._native_factors[division_aep_percent] = result
            return for_native_division(result, aep_percent)
        evaluation_aep = extended_mc_arf_evaluation_aep(aep_percent)
        result = prepared.arf.calculate(evaluation_aep, allow_rare_aep_extension=True)
        if evaluation_aep != aep_percent:
            # Bind the true rainfall AEP for once-only gross-storm application.
            return replace(
                result,
                aep_percent=aep_percent,
                method_steps=(*result.method_steps, "MC_FREQUENT_50_PERCENT_BOUNDARY_HOLD_APPROXIMATION"),
            )
        return result

    def materialise(
        self,
        *,
        pattern_source_order: int,
        sample_id: str,
        scenario_id: str,
        stratum_id: str,
        stratum_mass: Decimal,
        stratum_size: int,
        rainfall_aep_percent: Decimal,
        gross_depth_mm: Decimal,
        storm_initial_loss_mm: Decimal,
        division_aep_percent: Decimal | None = None,
        expected_original_tp_id: str | None = None,
        tp_bin_id: str | None = None,
        native_draw: NativeSampleDraw | None = None,
    ) -> EffectiveMCEvent:
        """Materialise one draw without sharing mutable event arrays or changing arithmetic."""
        fixed_context = self._fixed_context
        if fixed_context is not None and not _same_arr_context(fixed_context, MC_ARR_DECIMAL_CONTEXT):
            _fail("Fixed ARR cell arithmetic context changed; prepare a new cell")
        prepared = self._pattern_for(pattern_source_order, expected_original_tp_id, tp_bin_id)
        pattern = prepared.pattern
        preburst_depth_mm = self.preburst_depth_mm
        if not gross_depth_mm.is_finite() or gross_depth_mm < 0:
            _fail("B-sampled gross depth is not finite and nonnegative mm")
        context = self.float64_context
        cell = prepared.preburst_cell
        if context is None:
            # Pin the established #136 ARR arithmetic independently of caller context.
            with localcontext(MC_ARR_DECIMAL_CONTEXT):
                gross = RawHyetograph(
                    duration_min=pattern.duration_min,
                    timestep_min=pattern.timestep_min,
                    pattern_event_id=pattern.event_id,
                    pattern_region=pattern.region,
                    pattern_aep_band=pattern.aep_band,
                    pattern_area_bin=pattern.area_bin,
                    source_label="BoM 2016 IFD (raw gross rainfall)",
                    source_sha256=self.bom_source_sha256,
                    pattern_source_sha256=self.pattern_set.source_sha256,
                    probability_label=f"{rainfall_aep_percent}%",
                    source_rainfall_depth_mm=gross_depth_mm,
                    increments_mm=tuple(gross_depth_mm * step / 100 for step in pattern.increments_percent),
                    end_times_min=prepared.end_times_min,
                    total_mm=gross_depth_mm,
                    operations=("B_EXPLICIT_GROSS_DEPTH_MM", "SOURCE_TP_PERCENT_ONLY", "NO_ARF_OR_LOSS_YET"),
                )
                factor = self._decimal_arf(prepared, rainfall_aep_percent, division_aep_percent)
                areal = apply_arr2019_arf_to_bom_storm(gross, factor)
                arf_factor = factor.factor
                weights = pattern.increments_percent
                total = areal.total_mm
                bins = 0
                cell = prepared.preburst_cell
                if cell is not None:
                    preburst_depth_mm, weights, total = cell.prepare(pattern.duration_min, total, weights)
                    bins = len(weights) - len(pattern.increments_percent)
        else:
            numerical = context.prepare(
                pattern.duration_min, rainfall_aep_percent, gross_depth_mm, pattern.increments_percent, cell
            )
            arf_factor = computed_decimal(numerical.arf_factor)
            preburst_depth_mm = computed_decimal(numerical.preburst_depth_mm)
            weights = (
                *(computed_decimal(value) for value in numerical.preburst_prefix_percentages),
                *pattern.increments_percent,
            )
            total = computed_decimal(numerical.total_mm)
            bins = len(numerical.preburst_prefix_percentages)
        burst_initial_loss = _engine_initial_loss(self.preburst_policy, storm_initial_loss_mm, preburst_depth_mm)
        override: dict[str, object] = {
            "title": f"MC {pattern.duration_min} min {rainfall_aep_percent}% TP {pattern.event_id}",
            "timestep_hours": prepared.timestep_hours,
            "start_increment": 0,
            "calculation_increments": len(weights) + prepared.dry_tail_steps,
            "percentages": [str(value) for value in weights],
            "depths_mm": [str(total)] * len(self.model.storm.subarea_ids),
        }
        if bins:
            override.update(pattern_basis="combined_preburst_percent", preburst_bins=bins)
        return EffectiveMCEvent(
            preparation_profile=self.preparation_profile,
            float64_context=context,
            extended_arf=self.extended_arf,
            native_draw=native_draw,
            division_aep_percent=division_aep_percent,
            preburst_cell=cell,
            sample_id=sample_id,
            scenario_id=scenario_id,
            duration_min=pattern.duration_min,
            stratum_id=stratum_id,
            stratum_mass=stratum_mass,
            stratum_size=stratum_size,
            probability_weight=_event_weight(stratum_mass, stratum_size),
            original_tp_id=pattern.event_id,
            original_tp_order=pattern_source_order,
            rainfall_aep_percent=rainfall_aep_percent,
            gross_depth_mm=gross_depth_mm,
            arf_factor=arf_factor,
            storm_initial_loss_mm=storm_initial_loss_mm,
            preburst_depth_mm=preburst_depth_mm,
            loss_policy=self.preburst_policy,
            tp_source_kind=self.pattern_set.kind,
            tp_aep_band=pattern.aep_band,
            tp_area_bin=pattern.area_bin,
            tp_region=pattern.region,
            tp_bin_id=tp_bin_id,
            event=ProjectEvent(
                event_id_for_sample(sample_id),
                storm=override,
                losses={
                    "initial_loss_mm": str(burst_initial_loss),
                    "continuing": str(self.model.parameters.losses[0].continuing),
                },
            ),
        )


def materialise_arr_sample(
    *,
    model: RunModel,
    pattern_set: PatternSet,
    pattern_source_order: int,
    sample_id: str,
    scenario_id: str,
    stratum_id: str,
    stratum_mass: Decimal,
    stratum_size: int,
    rainfall_aep_percent: Decimal,
    gross_depth_mm: Decimal,
    bom_source_sha256: str,
    arf_region: str,
    storm_initial_loss_mm: Decimal,
    preburst_depth_mm: Decimal,
    preburst_policy: LossPolicy,
    dry_tail_min: int,
    preburst_selection: PreburstLossSelection | None = None,
    preburst_ratio_basis: bool = False,
    preburst_profile: PreburstProfile | None = None,
    expected_original_tp_id: str | None = None,
    tp_bin_id: str | None = None,
    preparation_profile: PreparationProfile = DECIMAL_PREPARATION,
    allow_research: bool = False,
) -> EffectiveMCEvent:
    """Materialise B's sampled depth/TP/IL using established ARR ARF exactly once.

    No rainfall-depth interpolation, TP draw or stochastic loss draw is made here.
    Only fixed IL/CL, one ISA/pluviograph, pervious subareas and fixed kc/m apply.
    """
    return PreparedARRMaterialiser(
        model=model,
        pattern_set=pattern_set,
        bom_source_sha256=bom_source_sha256,
        arf_region=arf_region,
        dry_tail_min=dry_tail_min,
        preburst_depth_mm=preburst_depth_mm,
        preburst_policy=preburst_policy,
        preburst_selection=preburst_selection,
        preburst_ratio_basis=preburst_ratio_basis,
        preburst_profile=preburst_profile,
        preparation_profile=preparation_profile,
        allow_research=allow_research,
    ).materialise(
        pattern_source_order=pattern_source_order,
        sample_id=sample_id,
        scenario_id=scenario_id,
        stratum_id=stratum_id,
        stratum_mass=stratum_mass,
        stratum_size=stratum_size,
        rainfall_aep_percent=rainfall_aep_percent,
        gross_depth_mm=gross_depth_mm,
        storm_initial_loss_mm=storm_initial_loss_mm,
        expected_original_tp_id=expected_original_tp_id,
        tp_bin_id=tp_bin_id,
    )


def build_mc_tuflow_rainfall(event: EffectiveMCEvent, *, column: str | None = None) -> PreparedRainfallBoundary:
    """Export actual production gross forcing before engine losses, without rerouting."""
    context = event.float64_context
    if context is not None and context.production_engineering:
        direct = event.project_event()
        if not isinstance(direct, PreparedProjectEvent):
            _fail("Missing admitted direct rainfall")
        seconds = direct.timestep_min * 60
        return build_prepared_tuflow_rainfall(
            kind="gross",
            columns=(direct.event_id if column is None else column,),
            time_edges_seconds=range(0, (len(direct.rainfall_mm) + 1) * seconds, seconds),
            depths_mm=(tuple(Decimal(repr(value)) for value in direct.rainfall_mm),),
        )
    require_mc_preparation(event.preparation_profile)
    storm = event.event.storm
    if storm is None:
        _fail("Missing prepared rainfall")
    start = storm.get("start_increment")
    if type(start) is not int or start != 0:
        _fail("Gross rainfall export requires an explicit zero start increment")
    weights = tuple(_decimal(v, "weight") for v in cast("list[object]", storm["percentages"]))
    total = _decimal(cast("list[object]", storm["depths_mm"])[0], "depth")
    bins = cast("int", storm.get("preburst_bins", 0))
    seconds, remainder = divmod(event.duration_min * 60, len(weights) - bins)
    if remainder:
        _fail("Export requires an exact integer-second grid")
    with localcontext(MC_ARR_DECIMAL_CONTEXT):
        denominator = sum(weights, Decimal(0))
        increments = tuple(total * value / denominator for value in weights)
    return build_prepared_tuflow_rainfall(
        kind="gross",
        columns=(event.event.event_id if column is None else column,),
        time_edges_seconds=range(0, (len(weights) + 1) * seconds, seconds),
        depths_mm=(increments,),
    )


def summarise_preburst_clamp(request_path: Path) -> dict[str, object]:
    """Count the omitted gross depth above sampled IL across the full prepared request."""
    count = affected = 0
    maximum = total = Decimal(0)
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        header = read_header(request_path)
        for item in iter_validated_effective_events(request_path, header):
            if item.loss_policy != "subtract_clamp":
                _fail("Clamp diagnostics require an explicitly clamped sample population")
            count += 1
            omitted = max(Decimal(0), item.preburst_depth_mm - item.storm_initial_loss_mm)
            affected += int(omitted > 0)
            maximum = max(maximum, omitted)
            total += omitted
        if not count:
            _fail("Incomplete clamped sample population")
        return {
            "trials": count,
            "affected_count": affected,
            "affected_fraction": str(Decimal(affected) / count),
            "maximum_omitted_depth_mm": str(maximum),
            "total_omitted_depth_mm": str(total),
            "limitation": "Burst-only zero floor omits preburst rainfall, runoff and storage history. Omitted depth above storm IL is not routed excess.",
        }
