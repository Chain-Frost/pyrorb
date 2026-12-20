"""Bounded optional SciPy search and descriptive calibration diagnostics.

Parameter order follows the insertion order of the supplied bounds. All callbacks
are serial. Neither successful convergence nor a low loss establishes uniqueness.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from itertools import combinations, pairwise
from numbers import Real
from types import ModuleType
from typing import Literal

from .calibration import MAX_TRIALS

Bounds = Mapping[str, tuple[float, float]]
Point = tuple[float, ...]


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _optional(name: str) -> ModuleType:
    try:
        return import_module(name)
    except ModuleNotFoundError as exc:
        message = "Calibration search requires the optional pyrorb[research] extra (SciPy >= 1.15)"
        raise ImportError(message) from exc


def _number(value: float) -> float:
    _check(
        not isinstance(value, bool) and isinstance(value, Real) and math.isfinite(value), "Expected a finite real value"
    )
    return float(value)


def _limits(bounds: Bounds, budget: int) -> tuple[tuple[float, float], ...]:
    _check(type(budget) is int and 1 <= budget <= MAX_TRIALS, "Invalid evaluation budget")
    _check(bool(bounds) and all(k.strip() and k == k.strip() for k in bounds), "Invalid parameter names")
    _check(len(bounds) <= 64, "Search supports at most 64 varying parameters")
    result = tuple((_number(lo), _number(hi)) for lo, hi in bounds.values())
    _check(all(lo < hi and math.isfinite(hi - lo) for lo, hi in result), "Expected increasing finite bounds")
    return result


def _rng(seed: int | None) -> object:
    _check(type(seed) is int and seed >= 0, "Expected a nonnegative integer seed")
    return _optional("numpy").random.default_rng(seed)


def latin_hypercube(bounds: Bounds, *, count: int, seed: int) -> tuple[Point, ...]:
    """Generate one reproducible stratified design, excluding each upper endpoint."""
    limits = _limits(bounds, count)
    qmc = _optional("scipy.stats.qmc")
    design = qmc.LatinHypercube(d=len(limits), rng=_rng(seed)).random(n=count)
    lows, highs = zip(*limits, strict=True)
    points = tuple(tuple(map(float, row)) for row in qmc.scale(design, lows, highs))
    for i, (lo, hi) in enumerate(limits):
        column = {p[i] for p in points}
        _check(len(column) == count and min(column) >= lo and max(column) < hi, "Unrepresentable Latin hypercube")
        strata = {int((value - lo) / (hi - lo) * count) for value in column}
        _check(strata == set(range(count)), "Unrepresentable Latin hypercube strata")
    return points


@dataclass(frozen=True, slots=True)
class Evaluation:
    point: Point
    loss: float


@dataclass(frozen=True, slots=True)
class SearchTrace:
    """Every objective call in order, including repeats and finite-difference probes."""

    method: Literal["differential_evolution", "least_squares"]
    parameters: tuple[str, ...]
    limits: tuple[tuple[float, float], ...]
    seed: int | None
    budget: int
    scipy_version: str
    evaluations: tuple[Evaluation, ...]
    converged: bool
    message: str

    @property
    def best(self) -> Evaluation:
        """Lowest observed loss, retaining the first exact tie."""
        return min(self.evaluations, key=lambda row: row.loss)


class _BudgetReachedError(Exception):
    """Internal stop for solver calls including numerical derivatives."""


def _solve(
    bounds: Bounds,
    budget: int,
    seed: int | None,
    start: Point | None,
    evaluate: Callable[[Point], float | Point],
) -> SearchTrace:
    limits = _limits(bounds, budget)
    names = tuple(bounds)
    history: list[Evaluation] = []
    width: int | None = None
    optimize = _optional("scipy.optimize")

    def record(values: Sequence[float]) -> float | Point:
        nonlocal width
        if len(history) >= budget:
            raise _BudgetReachedError
        point = tuple(map(float, values))
        _check(all(a <= x <= b for x, (a, b) in zip(point, limits, strict=True)), "Solver point outside bounds")
        result = evaluate(point)
        if start is not None:
            if not isinstance(result, tuple):
                message = "Expected a residual tuple"
                raise TypeError(message)
            _check(len(result) >= len(names), "Expected at least one residual per variable")
            width = len(result) if width is None else width
            _check(len(result) == width, "Residual length changed")
            loss = math.fsum(_number(x) ** 2 for x in result)
        else:
            if isinstance(result, tuple):
                message = "Expected a scalar objective"
                raise TypeError(message)
            loss = _number(result)
        history.append(Evaluation(point, _number(loss)))
        return result

    try:
        if start is None:
            _check(budget >= max(5, 5 * len(names)), "Budget must cover a population of five per dimension")
            outcome = optimize.differential_evolution(
                record, limits, rng=_rng(seed), popsize=5, polish=False, maxiter=budget, workers=1
            )
        else:
            _check(
                len(start) == len(names) and all(a <= _number(x) <= b for x, (a, b) in zip(start, limits, strict=True)),
                "Invalid starting point",
            )
            outcome = optimize.least_squares(
                record, start, bounds=tuple(zip(*limits, strict=True)), method="trf", max_nfev=budget, diff_step=1e-4
            )
        converged, message = bool(outcome.success), str(outcome.message)
    except RuntimeError as exc:
        # SciPy wraps TypeError and ValueError from its map call as worker errors.
        if start is None and isinstance(exc.__cause__, (ValueError, TypeError)):
            raise exc.__cause__ from None
        raise
    except _BudgetReachedError:
        converged, message = False, "Evaluation budget exhausted"
    return SearchTrace(
        "differential_evolution" if start is None else "least_squares",
        names,
        limits,
        seed,
        budget,
        str(_optional("scipy").__version__),
        tuple(history),
        converged,
        message,
    )


def differential_evolution(
    bounds: Bounds, objective: Callable[[Point], float], *, budget: int, seed: int
) -> SearchTrace:
    """Minimise a caller-defined scalar loss. Nonfinite losses or callback errors abort."""
    return _solve(bounds, budget, seed, None, objective)


def least_squares(bounds: Bounds, residuals: Callable[[Point], Point], *, start: Point, budget: int) -> SearchTrace:
    """Minimise sum of squared signed residuals with a finite-difference trust region."""
    return _solve(bounds, budget, None, start, residuals)


@dataclass(frozen=True, slots=True)
class Diagnostics:
    """Descriptive Spearman coefficients. Constant vectors yield None."""

    near_optimal: tuple[Evaluation, ...]
    sensitivity: dict[str, float | None]
    correlations: dict[tuple[str, str], float | None]


def diagnose(parameters: tuple[str, ...], evaluations: Sequence[Evaluation], *, absolute_gap: float) -> Diagnostics:
    """Summarise distinct evaluated points. The gap is measured in objective units."""
    _check(
        bool(parameters) and len(set(parameters)) == len(parameters) and all(k.strip() for k in parameters),
        "Expected distinct parameter names",
    )
    _check(_number(absolute_gap) >= 0 and bool(evaluations), "Expected evaluations and nonnegative gap")
    unique: dict[Point, float] = {}
    for row in evaluations:
        _check(len(row.point) == len(parameters), "Mismatched point dimension")
        point = tuple(map(_number, row.point))
        _check(unique.setdefault(point, _number(row.loss)) == row.loss, "Inconsistent repeated evaluation")
    minimum = min(unique.values())
    near = tuple(Evaluation(p, v) for p, v in unique.items() if v - minimum <= absolute_gap)
    columns = dict(zip(parameters, zip(*unique, strict=True), strict=True))
    losses = tuple(unique.values())
    stats = _optional("scipy.stats")

    def rank(x: Point, y: Point) -> float | None:
        if len(set(x)) < 2 or len(set(y)) < 2:
            return None
        return _number(float(stats.spearmanr(x, y).statistic))

    return Diagnostics(
        near,
        {k: rank(col, losses) for k, col in columns.items()},
        {(a, b): rank(columns[a], columns[b]) for a, b in combinations(parameters, 2)},
    )


def empirical_envelope(series: Sequence[tuple[Point, Point]], *, probabilities: Point) -> tuple[Point, ...]:
    """Pointwise linear empirical quantiles of equally weighted (physical hours, flow) pairs."""
    _check(
        bool(series) and bool(probabilities) and all(0 <= _number(p) <= 1 for p in probabilities),
        "Expected hydrographs and probabilities in [0,1]",
    )
    clock = tuple(map(_number, series[0][0]))
    _check(len(clock) >= 2 and all(x < y for x, y in pairwise(clock)), "Expected increasing physical times")
    for hours, flows in series:
        _check(tuple(map(_number, hours)) == clock and len(flows) == len(clock), "Hydrograph clock mismatch")
        _check(all(_number(q) >= 0 for q in flows), "Expected nonnegative flows")
    quantiles = _optional("numpy").quantile([q for _, q in series], probabilities, axis=0, method="linear")
    return tuple(tuple(map(float, row)) for row in quantiles)
