"""Ordered, spawn-safe evaluation of independent calibration work units."""

from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from typing import TypeVar

_T = TypeVar("_T")
_U = TypeVar("_U")


def ordered_map(function: Callable[[_T], _U], items: Sequence[_T], *, workers: int) -> tuple[_U, ...]:
    """Map coarse, pickleable jobs in input order. Worker failures propagate."""
    if type(workers) is not int or not 1 <= workers <= 61:
        message = "Expected 1 to 61 workers (portable process pool limit)"
        raise ValueError(message)
    if workers == 1 or len(items) <= 1:
        return tuple(map(function, items))
    with ProcessPoolExecutor(max_workers=min(workers, len(items)), mp_context=get_context("spawn")) as pool:
        return tuple(pool.map(function, items))
