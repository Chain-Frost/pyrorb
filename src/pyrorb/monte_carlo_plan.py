"""Pure, explicitly configured Monte Carlo samples; no routing or native-RORB claims.

The sampler implements the versioned project method in issue #145; native scientific
qualification remains independent of software correctness.
All probabilities are annual exceedance *fractions*; all stored numbers are decimal strings.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Context, Decimal, InvalidOperation, localcontext
from itertools import pairwise
from math import isfinite
from pathlib import Path
from statistics import NormalDist
from typing import TYPE_CHECKING, Never, cast

from pyrorb._cmd644.precision import store
from pyrorb.arr_arf import CMD_DIVISION_ARF_POLICY, EXTENDED_MC_ARF_POLICY
from pyrorb.arr_selection import temporal_pattern_label
from pyrorb.monte_carlo_native_sampling import (
    NATIVE_SAMPLING_POLICY,
    NO_PREBURST_POLICY,
    SAVED_RORBWIN_PERCENT_SAMPLING_POLICY,
    SAVED_RORBWIN_PREBURST_POLICY,
    SAVED_RORBWIN_REPEATED_RARE_SAMPLING_POLICY,
    SAVED_RORBWIN_SAMPLING_POLICY,
    NativeARFSelection,
    native_aep,
)

PLAN_FORMAT = "python-runoff-routing-mc-sample-plan"
SCHEMA_VERSION = 1
RNG_ALGORITHM = "hmac-sha256-53-v1"
RNG_DERIVATION = "canonical-json-domain-separated-v1"
# Explicit v1 choice: conditional TP on sampled AEP, loss independent of rainfall.
# Other conditional loss laws require a new reviewed and implemented profile.
JOINT_POLICY = "conditional-tp-on-aep__independent-storm-il-v1"
BOM2016_EXTENDED_IFD_PROFILE = "bom2016_poisson_ey_z_linear_depth_v1"
NATIVE_RAINFALL_PROFILE = "rorbwin-6.52-division-edge-log-reciprocal-aep/1"
NATIVE_WITHIN_STRATUM = "uniform-normal-coordinate/1"
_SAVED_PERCENT_POLICIES = (SAVED_RORBWIN_PERCENT_SAMPLING_POLICY, SAVED_RORBWIN_REPEATED_RARE_SAMPLING_POLICY)
_SAVED_SAMPLING_POLICIES = (SAVED_RORBWIN_SAMPLING_POLICY, *_SAVED_PERCENT_POLICIES)
NATIVE_JOINT_POLICY = "explicit-uniform-areal-pool__independent-storm-il/1"
NATIVE_LOSS_SOURCE = (
    "ARR Book 5 v4.2 Table 5.3.13 / SHA-256 28f8b8d8a4a9806d78557487e0a97a8832064909cc83af9306ee38c64096e1e7"
)
_NATIVE_IL_FACTORS = ("0.14", "0.39", "0.53", "0.68", "0.85", "1", "1.20", "1.40", "1.71", "2.26", "3.19")
_SAVED_POINT_CUTS = (Decimal("0.032"), Decimal("0.144"))
_SAVED_POINT_BANDS = ("rare", "intermediate", "frequent")
_NATIVE_POINT_RANK_OFFSET = {"rare": 20, "intermediate": 10, "frequent": 0}
MAX_SAMPLES = 1_000_000
MAX_STRATA = 1000

if TYPE_CHECKING:
    from pyrorb.arr_data import IFDDataset
    from pyrorb.arr_patterns import PatternSet
    from pyrorb.bom_ifd import BoMIFD, BoMProbability
# Pinned computation policy: isolated from callers' Decimal precision, rounding,
# traps and exponent limits. localcontext() must never inherit caller settings.
_SAMPLER_CONTEXT = Context(prec=60, rounding=ROUND_HALF_EVEN)
_MAX_MANIFEST_BYTES = 2 * 1024 * 1024
_MAX_SAMPLE_LINE_BYTES = 16 * 1024
_DIGEST_LENGTH = 64
_IFDAnchor = tuple[Decimal, Decimal, Decimal]
_IFDPoint = tuple[Decimal, Decimal, Decimal | None]
_IFDBracket = tuple[_IFDPoint, _IFDPoint]


@dataclass(frozen=True, slots=True)
class _PreparedIFD:
    """Validated source anchors and immutable adjacent brackets for one plan."""

    anchors: tuple[_IFDAnchor, ...]
    brackets: tuple[tuple[_IFDAnchor, _IFDAnchor], ...]
    native: bool = False
    clamp_rare_edge: bool = False


class SamplePlanError(ValueError):
    """Invalid sampling configuration, persisted plan or sample ledger."""


def _fail(message: str) -> Never:
    raise SamplePlanError(message)


def _obj(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        _fail(f"{label} must be a JSON object with string keys")
    candidate = cast("dict[object, object]", value)
    if any(not isinstance(key, str) for key in candidate):
        _fail(f"{label} must be a JSON object with string keys")
    return cast("dict[str, object]", value)


def _list(value: object, label: str) -> list[object]:
    if not isinstance(value, list):
        _fail(f"{label} must be a JSON array")
    return cast("list[object]", value)


def _keys(obj: dict[str, object], required: set[str], label: str, optional: set[str] | None = None) -> None:
    extra = set(obj).difference(required | (optional or set()))
    missing = required.difference(obj)
    if extra or missing:
        _fail(f"{label} has unexpected/missing keys: {sorted(extra)!r} / {sorted(missing)!r}")


def _name(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 128
        or value != value.strip()
        or any(ord(c) < 32 for c in value)
    ):
        _fail(f"{label} requires nonempty trimmed text without control characters")
    return value


def _decimal(value: object, label: str, *, minimum: Decimal = Decimal(0)) -> Decimal:
    if not isinstance(value, str):
        _fail(f"{label} must be a decimal string, not a JSON number")
    try:
        number = Decimal(value)
    except InvalidOperation:
        _fail(f"{label} must be a valid decimal")
    if not number.is_finite() or number < minimum or number.adjusted() > 300 or len(number.as_tuple().digits) > 60:
        _fail(f"{label} must be finite and within supported range")
    return number


def _prob(value: object, label: str) -> Decimal:
    number = _decimal(value, label)
    if number > 1:
        _fail(f"{label} exceeds one; use AEP fraction, not percent")
    return number


def _int(value: object, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        _fail(f"{label} requires an integer in {minimum}..{maximum}")
    return value


def _digest(value: object, label: str) -> str:
    if not isinstance(value, str) or len(value) != _DIGEST_LENGTH or any(c not in "0123456789abcdef" for c in value):
        _fail(f"{label} must be a lowercase SHA-256 hexadecimal digest")
    return value


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _sha(value: object) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    values: dict[str, object] = {}
    for key, value in pairs:
        if key in values:
            _fail(f"Duplicate JSON key: {key}")
        values[key] = value
    return values


def _reject_constant(value: str) -> Never:
    _fail(f"Nonstandard JSON constant: {value}")


def _decode(content: str) -> object:
    try:
        return json.loads(content, object_pairs_hook=_no_duplicates, parse_constant=_reject_constant)
    except (ValueError, TypeError):
        _fail("Invalid sample plan JSON")


def _normal_z(p: Decimal) -> Decimal:
    """Finite standard-normal nonexceedance coordinate, with explicit numeric domain."""
    if not 0 < p < 1:
        _fail("AEP probability must be strictly interior for normal-coordinate interpolation")
    with localcontext(_SAMPLER_CONTEXT):
        q = float(Decimal(1) - p)
    if not 0 < q < 1:
        _fail("Source AEP is outside representable normal-coordinate probability support")
    return Decimal(str(NormalDist().inv_cdf(q)))


def _check_spec(spec: dict[str, object]) -> _PreparedIFD:
    """Validate a pinned numerical policy before deriving a plan or any draw."""
    _keys(
        spec,
        {
            "schema_version",
            "policy",
            "scenario_id",
            "duration_min",
            "sources",
            "rng",
            "strata",
            "ifd",
            "tp_bins",
            "loss",
            "fixed_parameters",
            "arf_policy",
            "preburst_policy",
            "joint_policy",
            "within_stratum",
        },
        "spec",
        {"native_arf", "tp_pool_area_km2", "paired_fixed_loss_case"},
    )
    if spec["schema_version"] != SCHEMA_VERSION or type(spec["schema_version"]) is not int:
        _fail("Unsupported Monte Carlo sample-plan schema")
    policy = _obj(spec["policy"], "policy")
    _keys(policy, {"id", "version", "status"}, "policy")
    _name(policy["id"], "policy.id")
    _name(policy["version"], "policy.version")
    if policy["status"] not in {"provisional", "reviewed"}:
        _fail("policy.status must be provisional or reviewed")
    if policy["status"] == "reviewed" and (policy["id"], policy["version"]) != ("monte-carlo-statistics", "1"):
        _fail("Only the adopted monte-carlo-statistics/1 method may declare a reviewed project policy")
    _name(spec["scenario_id"], "scenario_id")
    _int(spec["duration_min"], "duration_min", 1, 10080)
    for key in ("arf_policy", "preburst_policy"):
        _name(spec[key], key)
    native = _check_sampling_policy(spec, policy)
    sources = _check_sources_and_rng(spec)
    strata = _check_strata(spec, native=native)
    prepared_ifd = _check_ifd(spec, strata, native=native)
    _check_extended_arf_policy(spec, policy)
    _check_temporal_patterns(spec, strata, native=native)
    if native:
        _check_native_inputs(spec, sources, strata)
    else:
        _check_loss(spec, sources)
    _check_fixed_parameters(spec)
    return prepared_ifd


def _check_sampling_policy(spec: dict[str, object], policy: dict[str, object]) -> bool:
    identity = f"{policy['id']}/{policy['version']}"
    native = identity in (NATIVE_SAMPLING_POLICY, *_SAVED_SAMPLING_POLICIES)
    expected = (NATIVE_JOINT_POLICY, NATIVE_WITHIN_STRATUM) if native else (JOINT_POLICY, "uniform_aep_mass_v1")
    if spec["joint_policy"] != expected[0]:
        _fail("Unsupported joint_policy: it must match the explicitly selected plan method")
    if spec["within_stratum"] != expected[1]:
        _fail("Within-stratum sampling must match the explicitly selected plan method")
    if native:
        preburst = SAVED_RORBWIN_PREBURST_POLICY if identity in _SAVED_SAMPLING_POLICIES else NO_PREBURST_POLICY
        if spec["arf_policy"] != CMD_DIVISION_ARF_POLICY or spec["preburst_policy"] != preburst:
            _fail("Native sampling requires shared division ARF and its declared preburst policy")
    elif {"native_arf", "tp_pool_area_km2"} & spec.keys():
        _fail("Explicit native sampling settings require the native sampling policy")
    return native


def _check_extended_arf_policy(spec: dict[str, object], policy: dict[str, object]) -> None:
    policies = (EXTENDED_MC_ARF_POLICY, CMD_DIVISION_ARF_POLICY)
    selected = spec["arf_policy"] in policies
    identity = f"{policy['id']}/{policy['version']}"
    if identity in (NATIVE_SAMPLING_POLICY, *_SAVED_SAMPLING_POLICIES):
        return
    if (selected or identity in policies) and spec["arf_policy"] != identity:
        _fail("Extended ARF selection requires the matching distinct Monte Carlo policy ID")
    if selected and _obj(spec["ifd"], "IFD")["interpolation"] != BOM2016_EXTENDED_IFD_PROFILE:
        _fail("Extended ARF requires the explicit extended BoM source profile")


def _check_sources_and_rng(spec: dict[str, object]) -> dict[str, object]:
    sources = _obj(spec["sources"], "sources")
    if not {"ifd", "temporal_patterns"}.issubset(sources):
        _fail("An original IFD and temporal-pattern source SHA-256 are required")
    for role, source_sha in sources.items():
        _name(role, "source role")
        _digest(source_sha, f"sources.{role}")
    rng = _obj(spec["rng"], "rng")
    _keys(rng, {"algorithm", "derivation", "root_seed"}, "rng")
    if rng["algorithm"] != RNG_ALGORITHM or rng["derivation"] != RNG_DERIVATION:
        _fail("Unsupported RNG algorithm or stream derivation")
    _int(rng["root_seed"], "rng.root_seed", 0, 2**64 - 1)
    return sources


def _check_strata(spec: dict[str, object], *, native: bool) -> list[object]:
    strata = _list(spec["strata"], "strata")
    if not 1 <= len(strata) <= MAX_STRATA:
        _fail("A bounded, nonempty set of rainfall strata is required")
    ids: set[str] = set()
    previous: Decimal | None = None
    allocated = 0
    for index, value in enumerate(strata):
        item = _obj(value, f"strata[{index}]")
        keys = {"id", "aep_lower", "aep_upper", "probability_mass", "count"}
        if native:
            keys.update(("z_frequent", "z_rare"))
        _keys(item, keys, "stratum")
        stratum_id = _name(item["id"], "stratum.id")
        if ":" in stratum_id or stratum_id in ids:
            _fail("Stratum IDs must be unique and cannot contain ':'")
        ids.add(stratum_id)
        lo = _prob(item["aep_lower"], "stratum.aep_lower")
        hi = _prob(item["aep_upper"], "stratum.aep_upper")
        if not lo < hi or hi == 1 or (previous is not None and previous != lo):
            _fail("Strata must be ascending, disjoint and contiguous; interior gaps/overlap are invalid")
        with localcontext(_SAMPLER_CONTEXT):
            width = hi - lo
        if _prob(item["probability_mass"], "stratum.probability_mass") != width:
            _fail("Stratum mass must equal its AEP interval width")
        allocated += _int(item["count"], "stratum.count", 0, MAX_SAMPLES)
        previous = hi
    if allocated > MAX_SAMPLES:
        _fail("Sample allocation exceeds bounded-plan limit")
    return strata


def _ifd_source_anchors(ifd: dict[str, object], *, native: bool, clamp_rare_edge: bool = False) -> _PreparedIFD:
    points = _list(ifd["points"], "ifd.points")
    if not 2 <= len(points) <= 128:
        _fail("IFD interpolation needs 2..128 source cells")
    previous_p: Decimal | None = None
    previous_depth: Decimal | None = None
    anchors: list[_IFDAnchor] = []
    for value in points:
        point = _obj(value, "ifd point")
        _keys(point, {"aep", "depth_mm", "label", "kind", "value"} if native else {"aep", "depth_mm"}, "ifd point")
        p = _prob(point["aep"], "ifd.aep")
        depth = _decimal(point["depth_mm"], "ifd.depth_mm")
        if not 0 < p < 1 or (previous_p is not None and p <= previous_p):
            _fail("IFD AEP must increase strictly and stay inside (0,1)")
        if previous_depth is not None and depth > previous_depth:
            _fail("IFD rainfall depth must not increase with AEP")
        _check_anchor_probability(ifd, point, p, native=native)
        anchors.append((p, depth, _native_normal_z(p) if native else _normal_z(p)))
        previous_p, previous_depth = p, depth
    return _PreparedIFD(tuple(anchors), tuple(pairwise(anchors)), native=native, clamp_rare_edge=clamp_rare_edge)


def _check_anchor_probability(ifd: dict[str, object], point: dict[str, object], p: Decimal, *, native: bool) -> None:
    if native:
        _name(point["label"], "IFD source probability label")
        if p != _native_source_aep(point["kind"], _decimal(point["value"], "IFD original probability")):
            _fail("Native IFD coordinate differs from the original probability convention")
    if ifd["interpolation"] == BOM2016_EXTENDED_IFD_PROFILE:
        with localcontext(_SAMPLER_CONTEXT):
            if not Decimal("0.0005") <= p <= 1 - Decimal(-12).exp():
                _fail("Extended BoM anchor outside 0.05% AEP to 12 EY")


def _check_ifd(spec: dict[str, object], strata: list[object], *, native: bool) -> _PreparedIFD:
    ifd = _obj(spec["ifd"], "ifd")
    _keys(ifd, {"source_id", "interpolation", "points"}, "ifd")
    _name(ifd["source_id"], "ifd.source_id")
    profiles = (NATIVE_RAINFALL_PROFILE,) if native else ("z_linear_depth_v1", BOM2016_EXTENDED_IFD_PROFILE)
    if ifd["interpolation"] not in profiles:
        _fail("Unsupported IFD interpolation; no silent interpolation/extrapolation")
    if (
        ifd["interpolation"] == BOM2016_EXTENDED_IFD_PROFILE
        and _obj(spec["policy"], "policy")["status"] != "provisional"
    ):
        _fail("Extended BoM probability conversion requires an explicitly provisional plan")
    policy = _obj(spec["policy"], "policy")
    policy_id = f"{policy['id']}/{policy['version']}"
    prepared = _ifd_source_anchors(
        ifd, native=native, clamp_rare_edge=policy_id == SAVED_RORBWIN_REPEATED_RARE_SAMPLING_POLICY
    )
    if native:
        _validate_native_geometry(ifd, strata, stored_percent_endpoints=policy_id in _SAVED_PERCENT_POLICIES)
        _validate_native_edge_depths(strata, prepared)
    elif (
        _prob(_obj(strata[0], "stratum")["aep_lower"], "stratum.aep_lower") < prepared.anchors[0][0]
        or _prob(_obj(strata[-1], "stratum")["aep_upper"], "stratum.aep_upper") > prepared.anchors[-1][0]
    ):
        _fail("Modelled AEP strata exceed measured IFD support; tail extrapolation is forbidden")
    return prepared


def _validate_native_edge_depths(strata: list[object], prepared: _PreparedIFD) -> None:
    for item in strata:
        row = _obj(item, "stratum")
        _native_edge_depth(_prob(row["aep_lower"], "rare division edge"), prepared)
        _native_edge_depth(_prob(row["aep_upper"], "frequent division edge"), prepared)


def _check_tp_choices(choices: Sequence[object], *, native: bool) -> None:
    if not 1 <= len(choices) <= 4096:
        _fail("Eligible TP population must be nonempty and bounded")
    total = Decimal(0)
    event_ids: set[str] = set()
    orders: set[int] = set()
    previous_order = 0
    with localcontext(_SAMPLER_CONTEXT):
        uniform = Decimal(1) / len(choices)
    for choice in choices:
        member = _obj(choice, "TP member")
        _keys(member, {"event_id", "source_order", "probability"}, "TP member")
        event_id = _name(member["event_id"], "TP source EventID")
        if event_id in event_ids:
            _fail("Duplicate TP EventID in conditional population")
        event_ids.add(event_id)
        source_order = _int(member["source_order"], "TP source order", 1, 1_000_000)
        if source_order in orders:
            _fail("Duplicate TP source order in conditional population")
        orders.add(source_order)
        weight = _prob(member["probability"], "TP conditional probability")
        if native and (weight != uniform or source_order <= previous_order):
            _fail("Native areal pool requires equal weights and original source order")
        previous_order = source_order
        with localcontext(_SAMPLER_CONTEXT):
            total += weight
    if not native and total != 1:
        _fail("TP conditional probabilities must sum to exactly one")


def _check_temporal_patterns(spec: dict[str, object], strata: list[object], *, native: bool) -> None:
    bins = _list(spec["tp_bins"], "tp_bins")
    if not 1 <= len(bins) <= 128:
        _fail("Temporal-pattern bins must be nonempty and bounded")
    if native:
        _check_native_tp_layout(spec, bins)
    expected_lo = _prob(_obj(strata[0], "stratum")["aep_lower"], "stratum.aep_lower")
    bin_ids: set[str] = set()
    for index, value in enumerate(bins):
        band = _obj(value, f"tp_bins[{index}]")
        _keys(band, {"id", "aep_lower", "aep_upper", "choices"}, "tp bin")
        bin_id = _name(band["id"], "tp bin ID")
        if bin_id in bin_ids:
            _fail("Duplicate temporal-pattern conditional-bin identity")
        bin_ids.add(bin_id)
        lo = _prob(band["aep_lower"], "TP bin lower")
        hi = _prob(band["aep_upper"], "TP bin upper")
        if lo != expected_lo or hi <= lo:
            _fail("TP conditional bins must cover all modelled rainfall AEP values without gaps/overlap")
        expected_lo = hi
        if not native:
            _check_extended_tp_band(spec, bin_id, lo, hi)
        _check_tp_choices(_list(band["choices"], "tp choices"), native=native)
    if expected_lo != _prob(_obj(strata[-1], "stratum")["aep_upper"], "stratum.aep_upper"):
        _fail("TP bins do not cover the entire rainfall probability domain")


def _check_native_tp_layout(spec: dict[str, object], bins: list[object]) -> None:
    rows = tuple(_obj(item, "native TP bin") for item in bins)
    identities = tuple(row.get("id") for row in rows)
    if (
        spec["preburst_policy"] == SAVED_RORBWIN_PREBURST_POLICY
        and _decimal(spec.get("tp_pool_area_km2"), "pool area") == 0
    ):
        if identities != _SAVED_POINT_BANDS or any(
            len(_list(row["choices"], "point TP members")) != 10 for row in rows
        ):
            _fail("Saved point patterns require ten members in each ordered probability band")
        if tuple(_prob(row["aep_upper"], "point TP boundary") for row in rows[:-1]) != _SAVED_POINT_CUTS:
            _fail("Saved point pattern bands must retain their source AEP boundaries")
    elif identities != ("areal",):
        _fail("Native sampling requires a single explicit areal pool")


def _check_extended_tp_band(spec: dict[str, object], bin_id: str, lo: Decimal, hi: Decimal) -> None:
    if spec["arf_policy"] not in (EXTENDED_MC_ARF_POLICY, CMD_DIVISION_ARF_POLICY):
        return
    if hi > Decimal("0.5") and bin_id != "frequent":
        _fail("Extended frequent rainfall requires an explicit frequent TP bin")
    if lo < Decimal("0.01") and bin_id not in {"rare", "very rare"}:
        _fail("Extended rare rainfall requires an explicit rare or very rare TP bin")


def _check_loss(spec: dict[str, object], sources: dict[str, object]) -> None:
    loss = _obj(spec["loss"], "loss")
    mode = loss.get("mode")
    if mode == "fixed_storm_il":
        _keys(loss, {"mode", "storm_il_mm"}, "loss")
        _decimal(loss["storm_il_mm"], "fixed storm IL")
        return
    if mode == "empirical_scaled_storm_il":
        _check_empirical_loss(loss, sources)
        return
    _fail("Loss mode must be explicitly fixed or source-specified empirical storm IL")


def _check_empirical_loss(loss: dict[str, object], sources: dict[str, object]) -> None:
    _keys(loss, {"mode", "source_id", "median_storm_il_mm", "cdf_quantiles"}, "loss")
    if "initial_loss" not in sources:
        _fail("Empirical loss sampling requires a hashed initial_loss source")
    _name(loss["source_id"], "loss.source_id")
    _decimal(loss["median_storm_il_mm"], "median storm IL")
    quantiles = _list(loss["cdf_quantiles"], "loss.cdf_quantiles")
    if not 2 <= len(quantiles) <= 4096:
        _fail("Empirical loss CDF needs 2..4096 points")
    prev_u: Decimal | None = None
    prev_ratio: Decimal | None = None
    table: list[tuple[Decimal, Decimal]] = []
    for item in quantiles:
        point = _obj(item, "loss quantile")
        _keys(point, {"nonexceedance", "ratio_to_median"}, "loss quantile")
        u = _prob(point["nonexceedance"], "loss nonexceedance probability")
        ratio = _decimal(point["ratio_to_median"], "loss median multiplier")
        if prev_u is not None and (u <= prev_u or ratio < cast("Decimal", prev_ratio)):
            _fail("Loss inverse CDF must be monotone with increasing nonexceedance probability")
        prev_u, prev_ratio = u, ratio
        table.append((u, ratio))
    if table[0][0] != 0 or table[-1][0] != 1:
        _fail("Empirical loss inverse table must cover CDF endpoints zero and one")
    if _linear_table(Decimal("0.5"), table) != 1:
        _fail("Standardised empirical loss inverse must have median factor one")


def _check_fixed_parameters(spec: dict[str, object]) -> None:
    fixed = _list(spec["fixed_parameters"], "fixed_parameters")
    if len(fixed) > 64:
        _fail("Too many fixed parameters")
    fixed_names: set[str] = set()
    for value in fixed:
        item = _obj(value, "fixed parameter")
        _keys(item, {"name", "value", "unit"}, "fixed parameter")
        key = _name(item["name"], "fixed parameter name")
        if key in fixed_names:
            _fail("Duplicate fixed parameter")
        fixed_names.add(key)
        _decimal(item["value"], "fixed parameter value", minimum=Decimal("-1e100"))
        _name(item["unit"], "fixed parameter unit")


def native_arr_initial_loss(median_mm: Decimal, *, stochastic: bool) -> dict[str, object]:
    """Configure fixed IL or the corrected ARR Book 5 Table 5.3.13 inverse."""
    if not stochastic:
        return {"mode": "fixed_storm_il", "storm_il_mm": str(median_mm)}
    return {
        "mode": "empirical_scaled_storm_il",
        "source_id": NATIVE_LOSS_SOURCE,
        "median_storm_il_mm": str(median_mm),
        "cdf_quantiles": [
            {"nonexceedance": f"{index / 10:.1f}", "ratio_to_median": ratio}
            for index, ratio in enumerate(_NATIVE_IL_FACTORS)
        ],
    }


def _check_native_inputs(spec: dict[str, object], sources: dict[str, object], strata: list[object]) -> None:
    try:
        NativeARFSelection.from_dict(spec.get("native_arf"))
    except (TypeError, ValueError) as exc:
        raise SamplePlanError(str(exc)) from exc
    if (
        _decimal(spec.get("tp_pool_area_km2"), "explicit TP pool area") == 0
        and spec["preburst_policy"] != SAVED_RORBWIN_PREBURST_POLICY
    ):
        _fail("Native sampling requires positive explicit areal pool area")
    _check_native_duration(spec, sources)
    if "initial_loss" in sources:
        _fail("Native sampling uses the pinned ARR loss table or fixed IL")
    loss = _obj(spec["loss"], "loss")
    _check_loss(spec, {**sources, "initial_loss": NATIVE_LOSS_SOURCE})
    if loss["mode"] == "empirical_scaled_storm_il":
        median = _decimal(loss["median_storm_il_mm"], "median storm IL")
        if loss != native_arr_initial_loss(median, stochastic=True):
            _fail("Native stochastic IL requires the pinned ARR Book 5 inverse")
    counts = {_int(_obj(row, "stratum")["count"], "count", 1, MAX_SAMPLES) for row in strata}
    if "continuing" not in {
        _obj(item, "fixed parameter")["name"] for item in _list(spec["fixed_parameters"], "fixed parameters")
    }:
        _fail("Native sampling requires an explicit fixed continuing loss")
    if len(counts) != 1:
        _fail("Native division plans require equal positive samples per division")


def _check_native_duration(spec: dict[str, object], sources: dict[str, object]) -> None:
    duration = _int(spec["duration_min"], "duration", 1, 10080)
    if spec["preburst_policy"] == SAVED_RORBWIN_PREBURST_POLICY:
        if not {"parameters", "data_hub"}.issubset(sources) or duration not in (
            60,
            120,
            180,
            360,
            540,
            720,
            1440,
            2160,
            2880,
            4320,
            5760,
            7200,
            8640,
            10080,
        ):
            _fail("Saved native sampling requires PAR and Data Hub identities and a witnessed saved duration")
        arf = _obj(spec["native_arf"], "native ARF")
        if arf["source_kind"] != "datahub" or arf["source_id"] != sources["data_hub"]:
            _fail("Saved native sampling ARF must bind its original Data Hub source")
    elif duration < 1440:
        _fail("Native sampling is admitted for long-duration plain bursts (at least 1440 minutes)")


def _native_normal_z(p: Decimal) -> Decimal:
    if not 0 < float(p) < 1:
        _fail("Native AEP is outside representable normal-coordinate support")
    return Decimal(str(-NormalDist().inv_cdf(float(p))))


def _native_source_aep(kind: object, value: Decimal) -> Decimal:
    with localcontext(_SAMPLER_CONTEXT):
        if value > 0:
            if kind == "AEP_PERCENT":
                return value / 100
            if kind == "EY":
                return 1 - (-value).exp()
            if kind == "AEP_ONE_IN":
                return 1 / value
    _fail("Native IFD requires positive explicit percentage AEP, EY or one-in-N anchors")


def native_ifd_from_bom(source: BoMIFD, duration_min: int) -> dict[str, object]:
    """Prepare labelled source anchors for the native division-edge rainfall profile."""
    if source.rainfall_unit != "mm" or duration_min not in source.durations_min:
        _fail("Native BoM IFD requires source depths in mm at the selected duration")
    points = [
        {
            "aep": str(_native_source_aep(probability.kind, probability.value)),
            "depth_mm": str(source.depth_mm_at(duration_min, probability)),
            "label": probability.label,
            "kind": probability.kind,
            "value": str(probability.value),
        }
        for probability in source.probabilities
    ]
    points.sort(key=lambda point: Decimal(point["aep"]))
    return {
        "source_id": source.label or "BoM IFD source",
        "interpolation": NATIVE_RAINFALL_PROFILE,
        "points": points,
    }


def native_rainfall_divisions(
    ifd: dict[str, object],
    divisions: int,
    samples_per_division: int,
    *,
    stored_percent_endpoints: bool = False,
) -> list[dict[str, object]]:
    """Build finite half-step divisions in ascending AEP order (native order reversed)."""
    _int(divisions, "division count", 2, MAX_STRATA)
    _int(samples_per_division, "samples per division", 1, MAX_SAMPLES // divisions)
    points = _list(ifd["points"], "IFD anchors")
    if len(points) < 2:
        _fail("Native divisions require two or more distinct source anchors")
    rare = _prob(_obj(points[0], "rare IFD anchor")["aep"], "rare IFD AEP")
    frequent = _prob(_obj(points[-1], "frequent IFD anchor")["aep"], "frequent IFD AEP")
    if stored_percent_endpoints:
        # The saved PAR profile forms the normal coordinate from a stored percent,
        # then stores the fraction again. Keep the exact labelled IFD anchors for depth interpolation.
        rare = Decimal(str(store(store(float(rare) * 100) / 100)))
        frequent = Decimal(str(store(store(float(frequent) * 100) / 100)))
    rare_z = _native_normal_z(rare)
    frequent_z = _native_normal_z(frequent)
    with localcontext(_SAMPLER_CONTEXT):
        step = (rare_z - frequent_z) / (divisions - 1)
        edges = [frequent_z + step * (Decimal(index) - Decimal("0.5")) for index in range(divisions + 1)]
        bounds = [(z, native_aep(z)) for z in reversed(edges)]
        if any(not 0 < lo < hi < 1 for (_, lo), (_, hi) in pairwise(bounds)):
            _fail("Native finite AEP boundaries must be distinct and strictly interior")
        return [
            {
                "id": f"h{index:04d}",
                "aep_lower": str(lo),
                "aep_upper": str(hi),
                "z_frequent": str(z_frequent),
                "z_rare": str(z_rare),
                "probability_mass": str(hi - lo),
                "count": samples_per_division,
            }
            for index, ((z_rare, lo), (z_frequent, hi)) in enumerate(pairwise(bounds))
        ]


def native_ifd_anchor_tokens(ifd: dict[str, object]) -> tuple[tuple[str, ...], ...]:
    """Standard field order for labelled IFD anchors in a saved request."""
    points = _list(ifd["points"], "IFD points")
    return tuple(
        tuple(_name(point[key], f"IFD {key}") for key in ("label", "kind", "value", "aep", "depth_mm"))
        for point in (_obj(item, "IFD source anchor") for item in points)
    )


def native_division_depth_bounds(
    source: BoMIFD, duration_min: int, aep_bounds: Iterable[tuple[Decimal, Decimal]], *, clamp_rare_edge: bool = False
) -> tuple[tuple[Decimal, Decimal], ...]:
    """Evaluate original IFD depths at each supplied frequent and rare division edge."""
    prepared = _ifd_source_anchors(
        native_ifd_from_bom(source, duration_min), native=True, clamp_rare_edge=clamp_rare_edge
    )
    return tuple(
        (_native_edge_depth(frequent, prepared), _native_edge_depth(rare, prepared)) for frequent, rare in aep_bounds
    )


def _validate_native_geometry(ifd: dict[str, object], strata: list[object], *, stored_percent_endpoints: bool) -> None:
    count = _int(_obj(strata[0], "stratum")["count"], "count", 1, MAX_SAMPLES)
    if strata != native_rainfall_divisions(ifd, len(strata), count, stored_percent_endpoints=stored_percent_endpoints):
        _fail("Native divisions must use the source endpoint-centred finite grid and equal allocations")


def native_areal_tp_bin(
    source: PatternSet, duration_min: int, pool_area_km2: Decimal, lower: Decimal, upper: Decimal
) -> dict[str, object]:
    """Select the complete explicit areal group in original source order."""
    if (
        source.kind != "areal"
        or not pool_area_km2.is_finite()
        or not 0 < pool_area_km2 <= 40000
        or pool_area_km2 != pool_area_km2.to_integral_value()
    ):
        _fail("Native temporal patterns require an explicit positive areal pool")
    choices: list[dict[str, object]] = []
    for order, pattern in enumerate(source.patterns, start=1):
        if pattern.duration_min != duration_min or pattern.area_bin != format(pool_area_km2, ".0f"):
            continue
        with localcontext(_SAMPLER_CONTEXT):
            valid = sum(pattern.increments_percent) == 100
        if not valid or pattern.aep_band is not None:
            _fail("Native areal pool requires complete unbanded patterns with exact 100% increments")
        choices.append({"event_id": pattern.event_id, "source_order": order})
    if not choices:
        _fail("Explicit duration and area has no areal temporal-pattern group")
    with localcontext(_SAMPLER_CONTEXT):
        for choice in choices:
            choice["probability"] = str(Decimal(1) / len(choices))
    _check_tp_choices(choices, native=True)
    return {"id": "areal", "aep_lower": str(lower), "aep_upper": str(upper), "choices": choices}


def _saved_point_tp_bins(
    source: PatternSet, duration_min: int, lower: Decimal, upper: Decimal
) -> list[dict[str, object]]:
    edges = (lower, *_SAVED_POINT_CUTS, upper)
    bins: list[dict[str, object]] = []
    for band, (lo, hi) in zip(_SAVED_POINT_BANDS, pairwise(edges), strict=True):
        choices = [
            {"event_id": pattern.event_id, "source_order": order, "probability": "0.1"}
            for order, pattern in enumerate(source.patterns, 1)
            if pattern.duration_min == duration_min and pattern.aep_band == band
        ]
        if len(choices) != 10:
            _fail("Saved point patterns require ten source members per duration and probability band")
        bins.append({"id": band, "aep_lower": str(lo), "aep_upper": str(hi), "choices": choices})
    return bins


def _extended_bom_aep(probability: BoMProbability) -> Decimal:
    """Map BoM2016 labels to annual-maximum coordinates under an explicit Poisson EY convention."""
    with localcontext(_SAMPLER_CONTEXT):
        if probability.kind == "AEP_PERCENT":
            result = probability.value / 100
        elif probability.kind == "AEP_ONE_IN":
            result = Decimal(1) / probability.value
        elif probability.kind == "EY":
            if probability.value > 12:
                _fail("Extended BoM design-rainfall coverage is limited to 12 EY")
            result = 1 - (-probability.value).exp()
        elif probability.kind == "ARI_YEARS":
            if probability.value not in (2, 5):
                _fail("Only the published BoM 2- and 5-year ARI anchors are admitted")
            result = 1 - (-Decimal(1) / probability.value).exp()
        else:
            _fail("Unrecognised BoM probability kind")
        if not Decimal("0.0005") <= result <= 1 - Decimal(-12).exp():
            _fail("Extended BoM design-rainfall coordinates must be within 0.05% AEP to 12 EY")
        return result


def ifd_from_bom(source: BoMIFD, duration_min: int, *, extended_probabilities: bool = False) -> dict[str, object]:
    """Bridge the source-preserving BoM reader into explicit rainfall-depth anchors.

    The default retains only percentage AEPs and the original v1 identity.
    Explicit extended preparation additionally maps EY and published 2/5-year
    ARI labels under the BoM2016 Poisson correspondence and one-in-N AEP as 1/N.
    This is a provisional rainfall coordinate, not an adopted runoff/annual law.
    Pin source.sha256 under sources.ifd. Source depths must already be in mm.
    """
    if source.rainfall_unit != "mm":
        _fail("BoM IFD input must be source depth in mm, not intensity in mm/h")
    if duration_min not in source.durations_min:
        _fail("Selected duration is not present in the original BoM IFD source")
    points: list[dict[str, str]] = []
    for probability in source.probabilities:
        if extended_probabilities:
            aep_fraction = _extended_bom_aep(probability)
        elif probability.kind == "AEP_PERCENT":
            with localcontext(_SAMPLER_CONTEXT):
                aep_fraction = probability.value / Decimal(100)
        else:
            continue
        points.append({"aep": str(aep_fraction), "depth_mm": str(source.depth_mm_at(duration_min, probability))})
    points.sort(key=lambda p: Decimal(p["aep"]))
    if len(points) < 2:
        _fail("Source BoM IFD needs two explicit percentage-AEP points or an explicit extended probability profile")
    if extended_probabilities and any(
        Decimal(left["aep"]) >= Decimal(right["aep"]) or Decimal(left["depth_mm"]) < Decimal(right["depth_mm"])
        for left, right in pairwise(points)
    ):
        _fail("Extended BoM anchors have duplicate coordinates or nonmonotonic depth")
    return {
        "source_id": source.label or "BoM IFD source",
        "interpolation": BOM2016_EXTENDED_IFD_PROFILE if extended_probabilities else "z_linear_depth_v1",
        "points": points,
    }


def ifd_from_arr(table: IFDDataset, duration_min: int) -> dict[str, object]:
    """Bridge the existing ARR table; caller pins original Data Hub source hash."""
    if table.probability_unit != "AEP_PERCENT" or table.depth_unit != "mm":
        _fail("ARR IFD requires original percentage AEP and millimetre depth")
    try:
        index = table.durations_min.index(duration_min)
    except ValueError:
        _fail("Requested duration absent from ARR source table")
    with localcontext(_SAMPLER_CONTEXT):
        points = [
            {"aep": str(aep / Decimal(100)), "depth_mm": str(depth)}
            for aep, depth in zip(table.aep_percent, table.depths_mm[index], strict=True)
        ]
    points.sort(key=lambda p: Decimal(p["aep"]))
    return {"source_id": table.name, "interpolation": "z_linear_depth_v1", "points": points}


def _population_spec(spec: dict[str, object]) -> dict[str, object]:
    result = cast("dict[str, object]", _decode(_json(spec)))
    for item in _list(result["strata"], "strata"):
        _obj(item, "stratum").pop("count")
    return result


def _domain(spec: dict[str, object]) -> dict[str, str]:
    strata = _list(spec["strata"], "strata")
    lo = _prob(_obj(strata[0], "stratum")["aep_lower"], "stratum.aep_lower")
    hi = _prob(_obj(strata[-1], "stratum")["aep_upper"], "stratum.aep_upper")
    with localcontext(_SAMPLER_CONTEXT):
        unallocated = sum(
            (
                _prob(item["probability_mass"], "stratum.mass")
                for item in (_obj(row, "stratum") for row in strata)
                if item["count"] == 0
            ),
            Decimal(0),
        )
        return {
            "convention": "AEP_FRACTION",
            "endpoint_rule": "[lower,upper); final upper closed; inverse draws strictly interior",
            "modelled_mass": str(hi - lo),
            "unallocated_stratum_mass": str(unallocated),
            "allocated_stratum_mass": str(hi - lo - unallocated),
            "lower_unmodelled_mass": str(lo),
            "upper_unmodelled_mass": str(1 - hi),
        }


def _case_id(value: object) -> str:
    identifier = _name(value, "loss case ID")
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", identifier) is None:
        _fail("Loss case IDs must be 1..80 ASCII letters, digits, underscores or hyphens, starting alphanumeric")
    return identifier


def _case_decimal(value: object, label: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        _fail(f"{label} must be numeric")
    return _decimal(str(value), label)


@dataclass(frozen=True, slots=True)
class LossCase:
    """An explicitly named fixed storm IL (mm) and CL (mm/h) pair."""

    case_id: str
    initial_loss_mm: Decimal
    continuing_loss_mm_h: Decimal

    def __post_init__(self) -> None:
        _case_id(self.case_id)
        object.__setattr__(self, "initial_loss_mm", _case_decimal(self.initial_loss_mm, "storm IL"))
        object.__setattr__(self, "continuing_loss_mm_h", _case_decimal(self.continuing_loss_mm_h, "CL"))

    def to_dict(self) -> dict[str, str]:
        return {
            "case_id": self.case_id,
            "initial_loss_mm": str(self.initial_loss_mm),
            "continuing_loss_mm_h": str(self.continuing_loss_mm_h),
        }


LossPair = tuple[float | Decimal, float | Decimal]


def _loss_case(raw: object) -> LossCase:
    if isinstance(raw, LossCase):
        return raw
    if not isinstance(raw, tuple):
        _fail("Each unnamed loss case must be one (IL mm, CL mm/h) tuple")
    pair = cast("tuple[object, ...]", raw)
    if len(pair) != 2:
        _fail("Each unnamed loss case must be one (IL mm, CL mm/h) tuple")
    il, cl = pair
    initial = _case_decimal(il, "storm IL")
    continuing = _case_decimal(cl, "CL")
    identifier = "loss-" + _sha([str(initial), str(continuing)])
    return LossCase(identifier, initial, continuing)


def _fixed_cl_for_pairing(spec: dict[str, object]) -> dict[str, object]:
    if spec["within_stratum"] != "uniform_aep_mass_v1" or _obj(spec["loss"], "loss")["mode"] != "fixed_storm_il":
        _fail("Paired fixed losses require an ordinary weighted fixed-storm-IL plan spec")
    for row in _list(spec["fixed_parameters"], "fixed_parameters"):
        parameter = _obj(row, "fixed parameter")
        if parameter["name"] == "continuing" and parameter["unit"] == "mm/h":
            _decimal(parameter["value"], "fixed continuing loss")
            return parameter
    _fail("Paired fixed losses require an explicit continuing parameter in mm/h")


def _paired_draw_population_id(spec: dict[str, object]) -> str | None:
    if "paired_fixed_loss_case" not in spec:
        return None
    _case_id(spec["paired_fixed_loss_case"])
    # Preserve the case-specific population hash. Only this explicitly opted-in
    # draw domain excludes the label and numerical values of the fixed losses.
    shared = _population_spec(spec)
    shared.pop("paired_fixed_loss_case")
    _fixed_cl_for_pairing(shared)["value"] = "0"
    _obj(shared["loss"], "loss")["storm_il_mm"] = "0"
    return _sha({"draw_policy": "common-fixed-il-cl/1", "population": shared})


@dataclass(frozen=True, slots=True)
class SamplePlan:
    """Immutable, canonical plan configuration plus stable and revision identities."""

    _spec_json: str
    population_id: str
    plan_id: str
    parent_plan_id: str | None = None
    # Exact source values and their fixed z coordinates, bound to this validated
    # plan only. Never included in persisted plan identity or equality.
    prepared_ifd: _PreparedIFD | None = field(default=None, init=False, repr=False, compare=False)
    _shared_draw_id: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # The domain is a property of the stored specification, not of the
        # optional prepared IFD cache. Reconstruction must retain the same draws.
        object.__setattr__(self, "_shared_draw_id", _paired_draw_population_id(self.spec()))

    @classmethod
    def create(cls, spec: dict[str, object], *, parent_plan_id: str | None = None) -> SamplePlan:
        # Serialize/reparse: detached copies cannot mutate a frozen plan's identity.
        cloned = _obj(_decode(_json(spec)), "spec")
        prepared_ifd = _check_spec(cloned)
        if parent_plan_id is not None:
            _digest(parent_plan_id, "parent_plan_id")
        plan = cls(_json(cloned), _sha(_population_spec(cloned)), _sha(cloned), parent_plan_id)
        # Direct construction or a subclass with different spec semantics retains
        # the original scalar path; only the canonical validated instance reuses.
        if cls is SamplePlan:
            object.__setattr__(plan, "prepared_ifd", prepared_ifd)
        return plan

    @classmethod
    def from_dict(cls, raw: object) -> SamplePlan:
        value = _obj(raw, "sample plan")
        _keys(
            value,
            {"format", "schema_version", "spec", "plan_id", "population_id", "parent_plan_id", "domain"},
            "sample plan",
        )
        if value["format"] != PLAN_FORMAT or value["schema_version"] != SCHEMA_VERSION:
            _fail("Unexpected persisted sample-plan format/version")
        parent = value["parent_plan_id"]
        if parent is not None and not isinstance(parent, str):
            _fail("parent_plan_id must be null or a SHA-256 digest")
        plan = cls.create(_obj(value["spec"], "spec"), parent_plan_id=parent)
        if plan.plan_id != value["plan_id"] or plan.population_id != value["population_id"]:
            _fail("Sample-plan revision/population hash mismatch")
        if _domain(plan.spec()) != value["domain"]:
            _fail("Sample-plan modelled/tail probability mass mismatch")
        return plan

    @property
    def draw_population_id(self) -> str:
        """Identity of the RNG domain, distinct from a paired case population."""
        return self._shared_draw_id or self.population_id

    def draw_sample_id(self, stratum_id: str, index: int) -> str:
        """Stable common-draw key for the stratum/index in this plan."""
        return _sample_id(self, stratum_id, index, shared=True)

    def spec(self) -> dict[str, object]:
        """Return a detached, validated configuration dictionary."""
        return _obj(_decode(self._spec_json), "spec")

    def to_dict(self) -> dict[str, object]:
        spec = self.spec()
        return {
            "format": PLAN_FORMAT,
            "schema_version": SCHEMA_VERSION,
            "spec": spec,
            "domain": _domain(spec),
            "plan_id": self.plan_id,
            "population_id": self.population_id,
            "parent_plan_id": self.parent_plan_id,
        }

    def extend(self, counts: dict[str, int]) -> SamplePlan:
        """Create a new immutable plan revision, retaining old sample IDs and draws."""
        spec = self.spec()
        strata = _list(spec["strata"], "strata")
        old_ids = {_obj(row, "stratum")["id"] for row in strata}
        if set(counts) != old_ids:
            _fail("Extension requires the complete existing stratum allocation")
        increased = False
        for row in strata:
            item = _obj(row, "stratum")
            old = _int(item["count"], "count", 0, MAX_SAMPLES)
            new = _int(counts[cast("str", item["id"])], "new count", old, MAX_SAMPLES)
            increased |= new > old
            item["count"] = new
        if not increased:
            _fail("An extension must increase at least one stratum count")
        return SamplePlan.create(spec, parent_plan_id=self.plan_id)


def create_paired_loss_plans(
    spec: dict[str, object], cases: Sequence[LossCase | LossPair]
) -> tuple[tuple[LossCase, SamplePlan], ...]:
    """Create fresh case plans in the supplied order, never a Cartesian product.

    The input is an ordinary fixed-loss spec, not saved sample records. Its
    loss values are placeholders replaced by each declared pair. Identical
    unnamed pairs require explicit distinct names. All other inputs are held.
    """
    if not cases:
        _fail("At least one explicit loss case is required")
    base = SamplePlan.create(spec)
    if "paired_fixed_loss_case" in base.spec():
        _fail("Use an ordinary plan specification, not an existing paired case")
    _fixed_cl_for_pairing(base.spec())
    result: list[tuple[LossCase, SamplePlan]] = []
    seen: set[str] = set()
    for raw in cases:
        case = _loss_case(raw)
        key = case.case_id.casefold()
        if key in seen:
            _fail("Duplicate loss case ID; name identical pairs separately")
        seen.add(key)
        case_spec = base.spec()
        case_spec["paired_fixed_loss_case"] = case.case_id
        _obj(case_spec["loss"], "loss")["storm_il_mm"] = str(case.initial_loss_mm)
        _fixed_cl_for_pairing(case_spec)["value"] = str(case.continuing_loss_mm_h)
        result.append((case, SamplePlan.create(case_spec)))
    return tuple(result)


def read_loss_cases(path: Path) -> tuple[LossCase, ...]:
    """Read a JSON list of explicit named pairs with exact decimal strings."""
    if path.stat().st_size > _MAX_MANIFEST_BYTES:
        _fail("Loss case list exceeds size limit")
    result: list[LossCase] = []
    for raw in _list(_decode(path.read_text(encoding="utf-8-sig")), "loss cases"):
        row = _obj(raw, "loss case")
        _keys(row, {"case_id", "initial_loss_mm", "continuing_loss_mm_h"}, "loss case")
        result.append(
            LossCase(
                _case_id(row["case_id"]),
                _decimal(row["initial_loss_mm"], "storm IL"),
                _decimal(row["continuing_loss_mm_h"], "CL"),
            )
        )
    return tuple(result)


def write_paired_loss_plans(directory: Path, spec: dict[str, object], cases: Sequence[LossCase | LossPair]) -> Path:
    """Write a new directory of ordinary immutable plans/ledgers and an ordered index."""
    plans = create_paired_loss_plans(spec, cases)
    directory.mkdir()
    index: list[dict[str, str]] = []
    for case, plan in plans:
        manifest, samples = write_sample_plan(directory / f"case-{case.case_id}", plan)
        index.append(
            {
                **case.to_dict(),
                "draw_population_id": plan.draw_population_id,
                "population_id": plan.population_id,
                "plan_id": plan.plan_id,
                "plan": manifest.name,
                "samples": samples.name,
            }
        )
    path = directory / "index.json"
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(index, handle, indent=2, allow_nan=False)
        handle.write("\n")
    return path


def create_native_areal_sample_plan(
    *,
    scenario_id: str,
    duration_min: int,
    ifd_source: BoMIFD,
    pattern_source: PatternSet,
    pool_area_km2: Decimal,
    division_count: int,
    samples_per_division: int,
    seed: int,
    arf: NativeARFSelection,
    initial_loss_mm: Decimal,
    continuing_loss_mm_h: Decimal,
    stochastic_initial_loss: bool,
    saved_par_sha256: str | None = None,
    data_hub_sha256: str | None = None,
) -> SamplePlan:
    """Build the versioned plan from caller-selected and source-identified inputs."""
    ifd = native_ifd_from_bom(ifd_source, duration_min)
    sources = {"ifd": ifd_source.sha256, "temporal_patterns": pattern_source.source_sha256}
    sampling_policy, preburst_policy = NATIVE_SAMPLING_POLICY, NO_PREBURST_POLICY
    if saved_par_sha256 is not None and data_hub_sha256 is not None:
        sources.update(parameters=saved_par_sha256, data_hub=data_hub_sha256)
        sampling_policy, preburst_policy = SAVED_RORBWIN_PERCENT_SAMPLING_POLICY, SAVED_RORBWIN_PREBURST_POLICY
        if ifd_source.terminal_probability_repeated:
            sampling_policy = SAVED_RORBWIN_REPEATED_RARE_SAMPLING_POLICY
    elif saved_par_sha256 is not None or data_hub_sha256 is not None:
        _fail("Saved Monte Carlo sampling requires both the PAR and Data Hub source SHA-256 values")
    strata = native_rainfall_divisions(
        ifd,
        division_count,
        samples_per_division,
        stored_percent_endpoints=sampling_policy in _SAVED_PERCENT_POLICIES,
    )
    lower = _prob(strata[0]["aep_lower"], "rare sampling support")
    upper = _prob(strata[-1]["aep_upper"], "frequent sampling support")
    bins = (
        _saved_point_tp_bins(pattern_source, duration_min, lower, upper)
        if sampling_policy in _SAVED_SAMPLING_POLICIES and pattern_source.kind == "point" and pool_area_km2 == 0
        else [native_areal_tp_bin(pattern_source, duration_min, pool_area_km2, lower, upper)]
    )
    policy_id, version = sampling_policy.rsplit("/", 1)
    return SamplePlan.create(
        {
            "schema_version": SCHEMA_VERSION,
            "policy": {"id": policy_id, "version": version, "status": "provisional"},
            "scenario_id": scenario_id,
            "duration_min": duration_min,
            "sources": sources,
            "rng": {"algorithm": RNG_ALGORITHM, "derivation": RNG_DERIVATION, "root_seed": seed},
            "within_stratum": NATIVE_WITHIN_STRATUM,
            "strata": strata,
            "ifd": ifd,
            "tp_pool_area_km2": str(pool_area_km2),
            "tp_bins": bins,
            "loss": native_arr_initial_loss(initial_loss_mm, stochastic=stochastic_initial_loss),
            "fixed_parameters": [{"name": "continuing", "value": str(continuing_loss_mm_h), "unit": "mm/h"}],
            "arf_policy": CMD_DIVISION_ARF_POLICY,
            "preburst_policy": preburst_policy,
            "joint_policy": NATIVE_JOINT_POLICY,
            "native_arf": arf.to_dict(),
        }
    )


def _draw(
    seed: int,
    plan: SamplePlan,
    spec: dict[str, object],
    stratum: dict[str, object],
    index: int,
    purpose: str,
) -> Decimal:
    """Adopted HMAC-SHA256/53-v1 stream: identity is independent of allocation and scheduling."""
    payload = {
        "namespace": "python-runoff-routing/mc-sampler",
        "version": 1,
        "population_id": plan.draw_population_id,
        "policy": spec["policy"],
        "sources": spec["sources"],
        "scenario_id": spec["scenario_id"],
        "duration_min": spec["duration_min"],
        "stratum_id": stratum["id"],
        "aep_lower": stratum["aep_lower"],
        "aep_upper": stratum["aep_upper"],
        "index": index,
        "purpose": purpose,
    }
    digest = hmac.new(seed.to_bytes(8, "big"), _json(payload).encode("utf-8"), hashlib.sha256).digest()
    bits = int.from_bytes(digest[:8], "big") >> 11
    with localcontext(_SAMPLER_CONTEXT):
        return Decimal(2 * bits + 1) / Decimal(2**54)


def _linear_table(x: Decimal, points: list[tuple[Decimal, Decimal]], *, descending: bool = False) -> Decimal:
    if x < points[0][0] or x > points[-1][0]:
        _fail("Requested probability is outside explicit table support; no extrapolation")
    for (x0, y0), (x1, y1) in pairwise(points):
        if x <= x1:
            with localcontext(_SAMPLER_CONTEXT):
                result = y0 + (x - x0) * (y1 - y0) / (x1 - x0)
            if result < 0 or (descending and result > y0):
                _fail("Invalid interpolated table value")
            return result
    return points[-1][1]


def _ifd_depth(p: Decimal, ifd: dict[str, object], prepared: _PreparedIFD | None = None) -> Decimal:
    """Z-linear *source depth* interpolation; never infer source AEP/EY conversions."""
    if prepared is not None:
        return _interpolate_ifd_anchors(p, prepared.anchors, prepared.brackets)
    # Preserve the scalar path for plans not admitted via create/from_dict.
    points = tuple(
        (_prob(pt["aep"], "IFD aep"), _decimal(pt["depth_mm"], "IFD depth"), None)
        for pt in (_obj(x, "IFD point") for x in _list(ifd["points"], "ifd.points"))
    )
    return _interpolate_ifd_anchors(p, points, pairwise(points))


def _interpolate_ifd_anchors(p: Decimal, points: tuple[_IFDPoint, ...], brackets: Iterable[_IFDBracket]) -> Decimal:
    if p < points[0][0] or p > points[-1][0]:
        _fail("Requested probability is outside explicit IFD support; no extrapolation")
    for (p0, d0, fixed_z0), (p1, d1, fixed_z1) in brackets:
        if p == p0:
            return d0
        if p == p1:
            return d1
        if p0 < p < p1:
            # z = inverse standard-normal CDF at rainfall *nonexceedance* 1-p.
            # The Normal coordinate does not assert normally distributed rainfall depth.
            z = _normal_z(p)
            z0 = _normal_z(p0) if fixed_z0 is None else fixed_z0
            z1 = _normal_z(p1) if fixed_z1 is None else fixed_z1
            with localcontext(_SAMPLER_CONTEXT):
                result = d0 + (d1 - d0) * (z - z0) / (z1 - z0)
            if result < 0:
                _fail("Negative IFD depth after z interpolation")
            return result
    _fail("No IFD bracket for a valid sampled probability")


def interpolate_ifd_depth(plan: SamplePlan, aep_fraction: Decimal) -> Decimal:
    """Adopted z-linear source depth interpolation, with exact anchors and no extrapolation."""
    if not aep_fraction.is_finite() or not 0 <= aep_fraction <= 1:
        _fail("AEP must be a finite fraction in [0,1]")
    prepared = plan.prepared_ifd
    if prepared is not None and prepared.native:
        if not prepared.anchors[0][0] <= aep_fraction <= prepared.anchors[-1][0]:
            _fail("Native IFD public lookup stays within the source anchors; only division edges extrapolate")
        return _native_edge_depth(aep_fraction, prepared)
    if plan.prepared_ifd is not None:
        return _interpolate_ifd_anchors(aep_fraction, plan.prepared_ifd.anchors, plan.prepared_ifd.brackets)
    return _ifd_depth(aep_fraction, _obj(plan.spec()["ifd"], "IFD"))


def _loss_value(u: Decimal, loss: dict[str, object]) -> tuple[Decimal | None, Decimal]:
    if loss["mode"] == "fixed_storm_il":
        return None, _decimal(loss["storm_il_mm"], "storm IL")
    quantiles = [
        (
            _prob(pt["nonexceedance"], "loss CDF"),
            _decimal(pt["ratio_to_median"], "loss ratio"),
        )
        for pt in (_obj(x, "loss quantile") for x in _list(loss["cdf_quantiles"], "loss quantiles"))
    ]
    ratio = _linear_table(u, quantiles)
    with localcontext(_SAMPLER_CONTEXT):
        mm = ratio * _decimal(loss["median_storm_il_mm"], "median storm IL")
    return ratio, mm


def inverse_storm_loss(plan: SamplePlan, nonexceedance: Decimal) -> tuple[Decimal | None, Decimal]:
    """Evaluate an explicitly source-identified loss inverse table or fixed storm IL."""
    if not nonexceedance.is_finite() or not 0 <= nonexceedance <= 1:
        _fail("Loss nonexceedance input must lie in [0,1]")
    spec = plan.spec()
    ratio, amount = _loss_value(nonexceedance, _obj(spec["loss"], "loss"))
    return (Decimal(1) if spec["within_stratum"] == NATIVE_WITHIN_STRATUM and ratio is None else ratio), amount


def _tp_selection(p: Decimal, u: Decimal, bins: list[object]) -> tuple[str, str, int]:
    for item in bins:
        band = _obj(item, "TP band")
        lo = _prob(band["aep_lower"], "TP lower")
        hi = _prob(band["aep_upper"], "TP upper")
        if lo <= p < hi or (p == hi and item is bins[-1]):
            cumulative = Decimal(0)
            for choice in _list(band["choices"], "TP choices"):
                member = _obj(choice, "TP choice")
                with localcontext(_SAMPLER_CONTEXT):
                    cumulative += _prob(member["probability"], "TP probability")
                if u < cumulative:
                    return (
                        _name(band["id"], "TP bin"),
                        _name(member["event_id"], "TP EventID"),
                        _int(member["source_order"], "TP order", 1, 1_000_000),
                    )
    _fail("No eligible TP could be selected; no missing-pattern substitution")


def _native_pool_size(bins: list[object]) -> int:
    return len(_list(_obj(bins[0], "areal TP pool")["choices"], "areal TP members"))


def _native_pool_rank(u: Decimal, size: int) -> int:
    with localcontext(_SAMPLER_CONTEXT):
        return min(1 + int(size * u), size)


def _native_sample_rank(u: Decimal, size: int, bin_id: str) -> int:
    return _native_pool_rank(u, size) + _NATIVE_POINT_RANK_OFFSET.get(bin_id, 0)


def _plan_tp_selection(p: Decimal, u: Decimal, bins: list[object], *, native: bool) -> tuple[str, str, int]:
    if not native:
        return _tp_selection(p, u, bins)
    for index, value in enumerate(bins):
        pool = _obj(value, "native TP pool")
        low, high = (_prob(pool[key], key) for key in ("aep_lower", "aep_upper"))
        if low <= p < high or (p == high and index == len(bins) - 1):
            choices = _list(pool["choices"], "native TP members")
            member = _obj(choices[_native_pool_rank(u, len(choices)) - 1], "native TP member")
            return (
                _name(pool["id"], "native pool ID"),
                _name(member["event_id"], "TP EventID"),
                _int(member["source_order"], "TP order", 1, 1_000_000),
            )
    _fail("Native sample AEP is outside the finite TP pool domain")


def select_temporal_pattern(plan: SamplePlan, aep_fraction: Decimal, uniform: Decimal) -> tuple[str, str, int]:
    """Select original TP EventID, with [lower, upper) bands and last upper inclusive."""
    spec = plan.spec()
    native = spec["within_stratum"] == NATIVE_WITHIN_STRATUM
    if (
        not aep_fraction.is_finite()
        or not uniform.is_finite()
        or not 0 <= uniform <= 1
        or (uniform == 1 and not native)
    ):
        _fail("Invalid temporal-pattern selection inputs")
    return _plan_tp_selection(aep_fraction, uniform, _list(spec["tp_bins"], "TP bins"), native=native)


@dataclass(frozen=True, slots=True)
class SampleRecord:
    """All effective B-stage draws required for replay, without any hydrograph."""

    plan_id: str
    sample_id: str
    stratum_id: str
    index: int
    scenario_id: str
    duration_min: int
    aep_fraction: Decimal
    event_probability_weight: Decimal
    gross_ifd_depth_mm: Decimal
    tp_bin_id: str
    tp_event_id: str
    tp_source_order: int
    tp_uniform: Decimal
    loss_uniform: Decimal | None
    storm_il_ratio_to_median: Decimal | None
    storm_initial_loss_mm: Decimal
    rainfall_normal_z: Decimal | None = None
    tp_pool_rank: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "plan_id": self.plan_id,
            "sample_id": self.sample_id,
            "stratum_id": self.stratum_id,
            "index": self.index,
            "scenario_id": self.scenario_id,
            "duration_min": self.duration_min,
            "aep_fraction": str(self.aep_fraction),
            "event_probability_weight": str(self.event_probability_weight),
            "gross_ifd_depth_mm": str(self.gross_ifd_depth_mm),
            "tp_bin_id": self.tp_bin_id,
            "tp_event_id": self.tp_event_id,
            "tp_source_order": self.tp_source_order,
            "tp_uniform": str(self.tp_uniform),
            "loss_uniform": None if self.loss_uniform is None else str(self.loss_uniform),
            "storm_il_ratio_to_median": None
            if self.storm_il_ratio_to_median is None
            else str(self.storm_il_ratio_to_median),
            "storm_initial_loss_mm": str(self.storm_initial_loss_mm),
            **({"rainfall_normal_z": str(self.rainfall_normal_z)} if self.rainfall_normal_z is not None else {}),
            **({"tp_pool_rank": self.tp_pool_rank} if self.tp_pool_rank is not None else {}),
        }

    @classmethod
    def from_dict(cls, value: object) -> SampleRecord:
        obj = _obj(value, "sample record")
        optional = {"rainfall_normal_z", "tp_pool_rank"}
        _keys(obj, set(cls.__dataclass_fields__) - optional, "sample record", optional)
        nullable = ("loss_uniform", "storm_il_ratio_to_median")
        return cls(
            plan_id=_digest(obj["plan_id"], "sample.plan_id"),
            sample_id=_name(obj["sample_id"], "sample.sample_id"),
            stratum_id=_name(obj["stratum_id"], "sample.stratum_id"),
            index=_int(obj["index"], "sample.index", 0, MAX_SAMPLES),
            scenario_id=_name(obj["scenario_id"], "sample.scenario_id"),
            duration_min=_int(obj["duration_min"], "sample.duration_min", 1, 10080),
            aep_fraction=_prob(obj["aep_fraction"], "sample.aep_fraction"),
            event_probability_weight=_prob(obj["event_probability_weight"], "sample.event_probability_weight"),
            gross_ifd_depth_mm=_decimal(obj["gross_ifd_depth_mm"], "sample.gross_ifd_depth_mm"),
            tp_bin_id=_name(obj["tp_bin_id"], "sample.tp_bin_id"),
            tp_event_id=_name(obj["tp_event_id"], "sample.tp_event_id"),
            tp_source_order=_int(obj["tp_source_order"], "sample.tp_source_order", 1, 1_000_000),
            tp_uniform=_prob(obj["tp_uniform"], "sample.tp_uniform"),
            loss_uniform=None if obj[nullable[0]] is None else _prob(obj[nullable[0]], "sample.loss_uniform"),
            storm_il_ratio_to_median=None
            if obj[nullable[1]] is None
            else _decimal(obj[nullable[1]], "sample.storm_il_ratio_to_median"),
            storm_initial_loss_mm=_decimal(obj["storm_initial_loss_mm"], "sample.storm_initial_loss_mm"),
            rainfall_normal_z=(
                _decimal(obj["rainfall_normal_z"], "sample normal coordinate", minimum=Decimal(-50))
                if "rainfall_normal_z" in obj
                else None
            ),
            tp_pool_rank=_int(obj["tp_pool_rank"], "TP pool rank", 1, 4096) if "tp_pool_rank" in obj else None,
        )


def sample_tp_label(plan: SamplePlan, sample: SampleRecord) -> str:
    """Derive a display alias from the plan's selected source order, not the draw order.

    Does not alter the plan, sample schema, random stream, or event identities.
    The plan and conditional bin remain necessary context for interpreting the label.
    """
    if sample.plan_id != plan.plan_id:
        _fail("Sample TP label requires the corresponding plan revision")
    for raw in _list(plan.spec()["tp_bins"], "TP bins"):
        band = _obj(raw, "TP bin")
        if band["id"] != sample.tp_bin_id:
            continue
        choices = [_obj(choice, "TP choice") for choice in _list(band["choices"], "TP choices")]
        orders = [_int(choice["source_order"], "TP source order", 1, 1_000_000) for choice in choices]
        if not any(
            choice["event_id"] == sample.tp_event_id and order == sample.tp_source_order
            for choice, order in zip(choices, orders, strict=True)
        ):
            _fail("Sample TP source identity is absent from the selected conditional bin")
        return temporal_pattern_label(1 + sum(order < sample.tp_source_order for order in orders))
    _fail("Sample TP conditional bin is absent from the plan")


def _sample_id(plan: SamplePlan, stratum_id: str, index: int, *, shared: bool = False) -> str:
    # Case sample IDs remain bound to case-specific effective inputs. A separate
    # shared-draw key is derived from the same stratum/index, without rebinding.
    population_id = plan.draw_population_id if shared else plan.population_id
    return f"mc:{_sha({'version': 1, 'population_id': population_id, 'stratum_id': stratum_id, 'index': index})}"


def iter_stratum_samples(
    plan: SamplePlan, stratum_id: str, *, start: int = 0, stop: int | None = None
) -> Iterator[SampleRecord]:
    """Reproducibly yield an arbitrary chunk of one stratum, independent of traversal."""
    spec = plan.spec()
    rows = [_obj(item, "stratum") for item in _list(spec["strata"], "strata")]
    matches = [row for row in rows if row["id"] == stratum_id]
    if len(matches) != 1:
        _fail("Unknown stratum ID")
    row = matches[0]
    count = _int(row["count"], "count", 0, MAX_SAMPLES)
    if count == 0:
        if start != 0 or stop not in {0, None}:
            _fail("Cannot draw from a zero-allocation stratum")
        return
    end = count if stop is None else _int(stop, "stop", 0, count)
    _int(start, "start", 0, end)
    lo = _prob(row["aep_lower"], "stratum lower")
    mass = _prob(row["probability_mass"], "stratum mass")
    with localcontext(_SAMPLER_CONTEXT):
        weight = mass / count
    bins = _list(spec["tp_bins"], "TP bins")
    ifd = _obj(spec["ifd"], "IFD")
    loss = _obj(spec["loss"], "loss")
    seed = _int(_obj(spec["rng"], "rng")["root_seed"], "root seed", 0, 2**64 - 1)
    prepared_ifd = _division_ifd(plan, spec, row)
    native = spec["within_stratum"] == NATIVE_WITHIN_STRATUM
    pool_size = _native_pool_size(bins) if native else 0
    for index in range(start, end):
        sample_id = _sample_id(plan, stratum_id, index)
        rain_u = _draw(seed, plan, spec, row, index, "rainfall")
        aep, normal_z, depth = _rainfall_draw(lo, mass, rain_u, ifd, prepared_ifd, native=native)
        tp_u = _draw(seed, plan, spec, row, index, "tp")
        tp_bin_id, event_id, source_order = _plan_tp_selection(aep, tp_u, bins, native=native)
        loss_u = _draw(seed, plan, spec, row, index, "loss") if loss["mode"] == "empirical_scaled_storm_il" else None
        ratio, storm_il = _loss_value(loss_u if loss_u is not None else Decimal("0.5"), loss)
        yield SampleRecord(
            plan_id=plan.plan_id,
            sample_id=sample_id,
            stratum_id=stratum_id,
            index=index,
            scenario_id=_name(spec["scenario_id"], "scenario"),
            duration_min=_int(spec["duration_min"], "duration", 1, 10080),
            aep_fraction=aep,
            event_probability_weight=weight,
            gross_ifd_depth_mm=depth,
            rainfall_normal_z=normal_z,
            tp_pool_rank=_native_sample_rank(tp_u, pool_size, tp_bin_id) if native else None,
            tp_bin_id=tp_bin_id,
            tp_event_id=event_id,
            tp_source_order=source_order,
            tp_uniform=tp_u,
            loss_uniform=loss_u,
            storm_il_ratio_to_median=Decimal(1) if native and ratio is None else ratio,
            storm_initial_loss_mm=storm_il,
        )


def iter_plan_samples(plan: SamplePlan) -> Iterator[SampleRecord]:
    """Canonical order only; callers can instead use disjoint arbitrary chunks."""
    for row in _list(plan.spec()["strata"], "strata"):
        yield from iter_stratum_samples(plan, cast("str", _obj(row, "stratum")["id"]))


def _rainfall_draw(
    lo: Decimal,
    mass: Decimal,
    u: Decimal,
    ifd: dict[str, object],
    prepared: _PreparedIFD | None,
    *,
    native: bool,
) -> tuple[Decimal, Decimal | None, Decimal]:
    with localcontext(_SAMPLER_CONTEXT):
        if native and prepared is not None:
            (p_rare, _, z_rare), (p_frequent, _, z_frequent) = prepared.anchors
            z = z_frequent + u * (z_rare - z_frequent)
            aep = native_aep(z)
            if not p_rare <= aep <= p_frequent:
                _fail("Native normal draw exceeds finite division support")
            return aep, z, _native_division_depth(z, prepared)
        aep = lo + mass * u
    return aep, None, _ifd_depth(aep, ifd, prepared)


def _native_edge_depth(p: Decimal, prepared: _PreparedIFD) -> Decimal:
    p0, d0, _ = prepared.anchors[0]
    p1, d1, _ = prepared.anchors[-1]
    if p <= p0:
        if prepared.clamp_rare_edge:
            return d0
        (_, _, _), (p1, d1, _) = prepared.brackets[0]
    elif p >= p1:
        (p0, d0, _), (_, _, _) = prepared.brackets[-1]
    else:
        (p0, d0, _), (p1, d1, _) = next((left, right) for left, right in prepared.brackets if left[0] <= p <= right[0])
    with localcontext(_SAMPLER_CONTEXT):
        d = d0 + (d1 - d0) * (p0 / p).log10() / (p0 / p1).log10()
    if not d.is_finite() or d < 0:
        _fail("Invalid IFD depth at finite division edge")
    return d


def _native_division_depth(z: Decimal, prepared: _PreparedIFD) -> Decimal:
    (_, d_rare, z_rare), (_, d_frequent, z_frequent) = prepared.anchors
    if not z_frequent < z < z_rare:
        _fail("Native draw normal coordinate is outside its division")
    with localcontext(_SAMPLER_CONTEXT):
        return d_frequent + (d_rare - d_frequent) * (z - z_frequent) / (z_rare - z_frequent)


def _division_ifd(plan: SamplePlan, spec: dict[str, object], row: dict[str, object]) -> _PreparedIFD | None:
    if spec["arf_policy"] != CMD_DIVISION_ARF_POLICY:
        return plan.prepared_ifd
    bounds = tuple(_prob(row[key], key) for key in ("aep_lower", "aep_upper"))
    if spec["within_stratum"] == NATIVE_WITHIN_STRATUM and plan.prepared_ifd is not None:
        anchors = tuple(
            (p, _native_edge_depth(p, plan.prepared_ifd), _decimal(row[key], key, minimum=Decimal(-50)))
            for p, key in zip(bounds, ("z_rare", "z_frequent"), strict=True)
        )
    else:
        anchors = tuple((p, interpolate_ifd_depth(plan, p), _normal_z(p)) for p in bounds)
    return _PreparedIFD(anchors, tuple(pairwise(anchors)))


def _validate_sample_identity(
    plan: SamplePlan,
    spec: dict[str, object],
    sample: SampleRecord,
    row: dict[str, object],
    count: int,
    prepared_ifd: _PreparedIFD | None,
) -> None:
    with localcontext(_SAMPLER_CONTEXT):
        expected_weight = _prob(row["probability_mass"], "mass") / count
    lo = _prob(row["aep_lower"], "lower")
    hi = _prob(row["aep_upper"], "upper")
    native = spec["within_stratum"] == NATIVE_WITHIN_STRATUM
    in_bounds = lo <= sample.aep_fraction <= hi if native else lo < sample.aep_fraction < hi
    if (
        sample.plan_id != plan.plan_id
        or sample.sample_id != _sample_id(plan, sample.stratum_id, sample.index)
        or sample.scenario_id != spec["scenario_id"]
        or sample.duration_min != spec["duration_min"]
        or sample.event_probability_weight != expected_weight
        or not in_bounds
    ):
        _fail("Sample provenance, identity, AEP or plan-revision weight mismatch")
    z = sample.rainfall_normal_z
    if native:
        if z is None or prepared_ifd is None or native_aep(z) != sample.aep_fraction:
            _fail("Native sample requires a matching saved normal coordinate and AEP")
        expected_depth = _native_division_depth(z, prepared_ifd)
    else:
        if z is not None:
            _fail("Legacy samples cannot declare a native normal coordinate")
        expected_depth = _ifd_depth(sample.aep_fraction, _obj(spec["ifd"], "IFD"), prepared_ifd)
    if sample.gross_ifd_depth_mm != expected_depth:
        _fail("Sample source-interpolated depth changed")


def _validate_sample_tp_and_loss(spec: dict[str, object], sample: SampleRecord) -> None:
    if not 0 < sample.tp_uniform < 1:
        _fail("Invalid temporal-pattern inverse draw")
    native = spec["within_stratum"] == NATIVE_WITHIN_STRATUM
    bins = _list(spec["tp_bins"], "TP bins")
    tp_id, event_id, source_order = _plan_tp_selection(sample.aep_fraction, sample.tp_uniform, bins, native=native)
    rank = _native_sample_rank(sample.tp_uniform, _native_pool_size(bins), tp_id) if native else None
    if sample.tp_pool_rank != rank:
        _fail("Sample temporal-pattern rank differs from the declared ordered pool")
    if (tp_id, event_id, source_order) != (sample.tp_bin_id, sample.tp_event_id, sample.tp_source_order):
        _fail("Sample selected an unavailable/incorrect conditional temporal pattern")
    loss = _obj(spec["loss"], "loss")
    if loss["mode"] == "empirical_scaled_storm_il":
        if sample.loss_uniform is None or not 0 < sample.loss_uniform < 1:
            _fail("Missing/invalid empirical loss primitive")
        ratio, mm = _loss_value(sample.loss_uniform, loss)
    else:
        if sample.loss_uniform is not None:
            _fail("Fixed storm loss cannot have a stochastic loss draw")
        ratio, mm = _loss_value(Decimal("0.5"), loss)
    factor = Decimal(1) if native and ratio is None else ratio
    if sample.storm_initial_loss_mm != mm or sample.storm_il_ratio_to_median != factor:
        _fail("Sample storm initial-loss interpretation/value mismatch")


def iter_validated_samples(
    plan: SamplePlan, records: Iterable[SampleRecord], *, require_complete: bool = True
) -> Iterator[SampleRecord]:
    """Validate unordered explicit samples without invoking the RNG."""
    spec = plan.spec()
    strata = {_name(r["id"], "stratum ID"): r for r in (_obj(x, "stratum") for x in _list(spec["strata"], "strata"))}
    divisions = {key: _division_ifd(plan, spec, row) for key, row in strata.items()}
    seen: set[tuple[str, int]] = set()
    for sample in records:
        row = strata.get(sample.stratum_id)
        if row is None:
            _fail("Sample refers to an unknown stratum")
        count = _int(row["count"], "count", 0, MAX_SAMPLES)
        if not 0 <= sample.index < count or (sample.stratum_id, sample.index) in seen:
            _fail("Duplicate or out-of-allocation sample index")
        seen.add((sample.stratum_id, sample.index))
        _validate_sample_identity(plan, spec, sample, row, count, divisions[sample.stratum_id])
        _validate_sample_tp_and_loss(spec, sample)
        yield sample
    if require_complete and len(seen) != sum(_int(r["count"], "count", 0, MAX_SAMPLES) for r in strata.values()):
        _fail("Incomplete sample ledger: positive-weight planned records are missing")


def validate_sample_records(
    plan: SamplePlan, records: Iterable[SampleRecord], *, require_complete: bool = True
) -> None:
    """Check every sample and total allocated weight without invoking any RNG."""
    for _ in iter_validated_samples(plan, records, require_complete=require_complete):
        pass


def write_sample_plan(prefix: Path, plan: SamplePlan) -> tuple[Path, Path]:
    """Write inspectable JSON manifest and bounded JSONL sample rows; no overwrite."""
    manifest = prefix.with_suffix(".plan.json")
    ledger = prefix.with_suffix(".samples.jsonl")
    if manifest.exists() or ledger.exists():
        _fail("Sample-plan path already exists; do not overwrite an immutable revision")
    # The reader's bound applies to exact encoded bytes. Reject before either
    # file is created; writing an unreadable immutable plan is not permitted.
    manifest_content = json.dumps(plan.to_dict(), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if len(manifest_content.encode("utf-8")) > _MAX_MANIFEST_BYTES:
        _fail("Sample-plan manifest exceeds size limit; no files created")
    with manifest.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(manifest_content)
    created_ledger = False
    try:
        with ledger.open("x", encoding="utf-8", newline="\n") as handle:
            created_ledger = True
            for record in iter_plan_samples(plan):
                handle.write(_json(record.to_dict()) + "\n")
    except Exception:
        # Never unlink a ledger that another writer created while this pair was being opened.
        if created_ledger:
            ledger.unlink(missing_ok=True)
        manifest.unlink(missing_ok=True)
        raise
    return manifest, ledger


def read_sample_plan(path: Path) -> SamplePlan:
    if path.stat().st_size > _MAX_MANIFEST_BYTES:
        _fail("Sample-plan manifest exceeds size limit")
    return SamplePlan.from_dict(_decode(path.read_text(encoding="utf-8")))


def iter_saved_sample_records(path: Path, plan: SamplePlan, *, require_complete: bool = True) -> Iterator[SampleRecord]:
    """Bounded streaming ledger verification and replay without sampling again."""

    def _records() -> Iterator[SampleRecord]:
        with path.open("r", encoding="utf-8") as handle:
            for i in range(MAX_SAMPLES + 1):
                # Bound per-line memory before parsing; never read an unbounded arbitrary input line.
                line = handle.readline(_MAX_SAMPLE_LINE_BYTES + 1)
                if not line:
                    return
                if len(line.encode("utf-8")) > _MAX_SAMPLE_LINE_BYTES or not line.endswith("\n"):
                    _fail("Sample row exceeds maximum size or is unterminated")
                if i >= MAX_SAMPLES:
                    _fail("Sample ledger exceeds bounded-plan limit")
                yield SampleRecord.from_dict(_decode(line))

    yield from iter_validated_samples(plan, _records(), require_complete=require_complete)


def read_sample_records(path: Path, plan: SamplePlan, *, require_complete: bool = True) -> list[SampleRecord]:
    """Convenience for bounded small studies; use iter_saved_sample_records for large studies."""
    return list(iter_saved_sample_records(path, plan, require_complete=require_complete))


def normal_coordinate_strata(z_edges: tuple[float, ...], counts: tuple[int, ...]) -> list[dict[str, object]]:
    """Convert increasing nonexceedance-normal z bin edges to ascending AEP strata.

    Returned order is rare-to-frequent in increasing AEP, reversing input z-bin
    counts to preserve each bin's allocation and its true nonuniform p mass.
    """
    if len(z_edges) < 2 or len(counts) != len(z_edges) - 1 or any(not isfinite(z) for z in z_edges):
        _fail("Finite normal-coordinate edges require one sample count per stratum")
    if any(a >= b for a, b in pairwise(z_edges)):
        _fail("Normal-coordinate strata must be strictly increasing")
    probability_edges = [Decimal(str(1 - NormalDist().cdf(z))) for z in reversed(z_edges)]
    if any(a >= b or a <= 0 or b >= 1 for a, b in pairwise(probability_edges)):
        _fail("Normal-coordinate CDF endpoints must be distinct strictly interior AEP fractions")
    allocations = reversed(counts)
    with localcontext(_SAMPLER_CONTEXT):
        return [
            {"id": f"h{i:04d}", "aep_lower": str(a), "aep_upper": str(b), "probability_mass": str(b - a), "count": n}
            for i, (a, b, n) in enumerate(zip(probability_edges[:-1], probability_edges[1:], allocations, strict=True))
        ]
