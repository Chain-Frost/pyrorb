"""Per-source rainfall and distinct IL/CL or IL/RoC transitions."""

from dataclasses import dataclass
from fractions import Fraction
from math import fsum

from .models import Event, NumberInput
from .precision import (
    UnsupportedNumericPath,
    add53,
    div53,
    fraction,
    mul53,
    store_rational,
    sub53,
)


@dataclass(frozen=True, slots=True)
class LossCrossing:
    """One-based diagnostic crossing bin; None when initial loss never crosses."""

    source_id: int
    bin_one_based: int | None
    signed_remaining: Fraction
    equality_bins_before_crossing: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Preparation:
    """All bins and source arrays, preserving input source order."""

    denominator: float
    rain: tuple[tuple[float, ...], ...]
    after_initial: tuple[tuple[float, ...], ...]
    excess: tuple[tuple[float, ...], ...]
    hydrographs: tuple[tuple[float, ...], ...]
    crossings: tuple[LossCrossing, ...]
    seconds: float
    continuing_allowance: Fraction


def _pervious_fraction(value: NumberInput, source_id: int) -> Fraction:
    """Reject impossible direct-kernel FI values before loss transitions."""
    if not 0 <= value.stored <= 1:
        message = f"source {source_id}: impervious fraction outside [0, 1]"
        raise UnsupportedNumericPath(message)
    return sub53(Fraction(1), fraction(value.stored))


def _effective_excess(after: float, allowance: Fraction, coefficient: float, mode: int) -> float:
    """Keep the two different loss formulations separate from the source loop."""
    if mode == 2:
        return store_rational(mul53(fraction(after), fraction(coefficient)))
    return store_rational(max(Fraction(), sub53(fraction(after), allowance)))


def source_loss_parameters(event: Event, source_index: int, allowance: Fraction) -> tuple[float, Fraction]:
    """Resolve the initial loss and per-step continuing loss for one source."""
    if event.interstation:
        area = next(area for area in event.interstation if source_index in area.source_ids)
        return area.il.stored, mul53(fraction(area.cl.stored), fraction(event.h.stored))
    return event.il.stored, allowance


def fit_observed_losses(event: Event, observations: tuple[tuple[float, ...], ...]) -> tuple[float, ...]:
    """Balance net observed runoff against rainfall excess for each ordered area."""
    prepared = prepare(event)
    volumes = tuple(fsum(values) * prepared.seconds for values in observations)
    if not event.interstation:
        return (_balance_area_loss(event, prepared, tuple(range(1, event.source_count + 1)), volumes[0]),)
    return tuple(
        _balance_area_loss(event, prepared, area.source_ids, volume - fsum(volumes[i] for i in area.upstream_areas))
        for area, volume in zip(event.interstation, volumes, strict=True)
    )


def _balance_area_loss(event: Event, prepared: Preparation, source_ids: tuple[int, ...], target: float) -> float:
    bins = sorted(
        (fraction(depth), fraction(event.areas[source_id - 1].stored) * 1000)
        for source_id in source_ids
        for depth in prepared.after_initial[source_id - 1]
        if depth > 0
    )
    volume = sum((depth * scale for depth, scale in bins), Fraction())
    if target <= 0 or target > volume:
        message = "Observed runoff volume must be positive and at most rainfall excess after initial loss"
        raise UnsupportedNumericPath(message)
    if event.loss_model == 2:
        return store_rational(fraction(target) / volume)
    area_sum = sum((scale for _, scale in bins), Fraction())
    for depth, scale in bins:
        allowance = (volume - fraction(target)) / area_sum
        if allowance <= depth:
            return store_rational(allowance / fraction(event.h.stored))
        volume -= depth * scale
        area_sum -= scale
    message = "No continuing loss satisfies the observed runoff volume"
    raise UnsupportedNumericPath(message)


def rainfall_denominator(weights: tuple[NumberInput, ...]) -> float:
    """Accumulate weights in source order using CMD stores."""
    total = Fraction()
    for weight in weights:
        total = add53(total, fraction(weight.stored))
    return store_rational(total)


def weighted_depth(weight: float, denominator: float, depth: float) -> float:
    """Gross rainfall in one bin before any per-source losses."""
    return store_rational(mul53(div53(fraction(weight), fraction(denominator)), fraction(depth)))


def prepare(event: Event) -> Preparation:
    """Apply C06-C10 with separately rounded p53 operations and source ownership."""
    denominator = rainfall_denominator(event.weights)
    if denominator <= 0 and event.source_count and not event.interval_depths:
        message = "stored rainfall weight denominator nonpositive"
        raise UnsupportedNumericPath(message)
    duration = store_rational(mul53(fraction(event.h.stored), Fraction(3600)))
    if duration <= 0:
        message = "stored timestep duration nonpositive"
        raise UnsupportedNumericPath(message)
    reciprocal_duration = div53(Fraction(1), fraction(duration))
    if event.loss_model == 2 and not 0.0 <= event.cl.stored <= 1.0:
        message = "runoff coefficient must be a fraction in [0, 1]"
        raise UnsupportedNumericPath(message)
    allowance = mul53(fraction(event.cl.stored), fraction(event.h.stored)) if event.loss_model == 1 else Fraction()
    all_rain: list[tuple[float, ...]] = []
    all_post: list[tuple[float, ...]] = []
    all_excess: list[tuple[float, ...]] = []
    all_flows: list[tuple[float, ...]] = []
    crossings: list[LossCrossing] = []

    rainfall = event.interval_depths or event.weights
    for source_index, (area, impervious) in enumerate(zip(event.areas, event.impervious, strict=True), 1):
        depth = event.depths[source_index - 1].stored if not event.interval_depths else 0.0
        flow_scale = mul53(mul53(Fraction(1000), fraction(area.stored)), reciprocal_duration)
        pervious = _pervious_fraction(impervious, source_index)
        initial_loss, source_allowance = source_loss_parameters(event, source_index, allowance)
        remaining = mul53(pervious, fraction(initial_loss))
        effective_allowance = mul53(source_allowance, pervious)
        crossed = False
        crossing_bin: int | None = None
        equality_bins: list[int] = []
        rain: list[float] = []
        post: list[float] = []
        excess: list[float] = []
        flow: list[float] = [0.0]
        for bin_index, value in enumerate(rainfall, 1):
            amount = value.stored if event.interval_depths else weighted_depth(value.stored, denominator, depth)
            rain.append(amount)
            if crossed:
                after = amount
            else:
                remaining = sub53(remaining, fraction(amount))
                if remaining < 0:
                    crossing_bin = bin_index
                    crossed = True
                    after = store_rational(-remaining)
                else:
                    after = 0.0
                    if remaining == 0:
                        equality_bins.append(bin_index)
            post.append(after)
            excess_amount = _effective_excess(after, effective_allowance, event.cl.stored, event.loss_model)
            excess.append(excess_amount)
            flow.append(store_rational(mul53(fraction(excess_amount), flow_scale)))
        flow.extend(0.0 for _ in range(event.n - len(rainfall)))
        all_rain.append(tuple(rain))
        all_post.append(tuple(post))
        all_excess.append(tuple(excess))
        all_flows.append(tuple(flow))
        crossings.append(LossCrossing(source_index, crossing_bin, remaining, tuple(equality_bins)))
    return Preparation(
        denominator,
        tuple(all_rain),
        tuple(all_post),
        tuple(all_excess),
        tuple(all_flows),
        tuple(crossings),
        duration,
        allowance,
    )
