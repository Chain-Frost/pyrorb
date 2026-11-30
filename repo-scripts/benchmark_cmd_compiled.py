"""Opt-in authored CMD numerical benchmark; no production campaign or private inputs."""

from __future__ import annotations

import argparse
import json
import platform
import time
from dataclasses import replace
from importlib.metadata import version

from runoff_routing._cmd644.compiled import prepare_compiled
from runoff_routing._cmd644.geometry import Geometry, compute_geometry
from runoff_routing._cmd644.models import Control, Event, NumberInput
from runoff_routing._cmd644.precision import UnsupportedNumericPath, store
from runoff_routing._cmd644.preparation import prepare
from runoff_routing._cmd644.routing import NetworkResult, route_network


def number(value: float) -> NumberInput:
    """Use the same admitted binary32 representation as the public adapter."""
    return NumberInput(str(value), float(value), store(float(value)))


def authored_event() -> Event:
    """Eleven sources, seventeen reaches, two prints, 24 wet bins and 201 samples."""
    controls = [Control(1, number(1.2))]
    for i in range(5):
        controls.extend(
            (
                Control(2, number(0.9)),
                Control(3, number(0)),
                Control(1, number(1.7)),
                Control(4, number(0)),
                Control(5, number(2.1)),
            )
        )
        if i == 1:
            controls.append(Control(7, number(0)))
    controls.extend((Control(5, number(0)), Control(7, number(0))))
    return Event(
        "authored",
        "",
        "",
        tuple(controls),
        tuple(number(2 + i * 0.2) for i in range(11)),
        tuple(number(40 + i * 2) for i in range(11)),
        (number(0),) * 11,
        tuple(number(1 + i % 7) for i in range(24)),
        number(0.5),
        number(2.5),
        number(0.8),
        number(5),
        number(1),
        200,
    )


def variant(event: Event, index: int, *, include_linear: bool = False) -> Event:
    """Varied depths, zero events and both loss modes; linear edge controls optional."""
    if index % 10 == 0:
        return replace(event, depths=(number(0),) * 11)
    return replace(
        event,
        depths=tuple(number(value.stored * (0.6 + (index % 73) / 40)) for value in event.depths),
        loss_model=2 if index % 4 == 0 else 1,
        cl=number(0.5 if index % 4 == 0 else 1.0),
        m=number(1.0 if include_linear and index % 5 == 0 else 0.8),
    )


def run_event(event: Event, geometry: Geometry, *, compiled: bool) -> NetworkResult:
    """Use shared ordered execution and existing immutable prepared geometry."""
    preparation = prepare_compiled(event) if compiled else prepare(event)
    return route_network(event, geometry, preparation, compiled=compiled)


def measure(events: tuple[Event, ...], geometry: Geometry, *, compiled: bool) -> dict[str, float | int]:
    """Time only numerical preparation/routing on already constructed events."""
    start = time.perf_counter()
    failures = 0
    for event in events:
        try:
            run_event(event, geometry, compiled=compiled)
        except UnsupportedNumericPath:
            failures += 1
    elapsed = time.perf_counter() - start
    return {
        "attempted": len(events),
        "completed": len(events) - failures,
        "numerical_refusals": failures,
        "seconds": elapsed,
        "completed_per_second": (len(events) - failures) / elapsed,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=1000)
    parser.add_argument("--reference-events", type=int, default=12)
    args = parser.parse_args()
    if args.events < 1 or args.reference_events < 1:
        parser.error("event counts must be positive")
    event = authored_event()
    geometry = compute_geometry(event)
    warm_start = time.perf_counter()
    run_event(variant(event, 1), geometry, compiled=True)
    warm_seconds = time.perf_counter() - warm_start
    events = tuple(variant(event, i) for i in range(args.events))
    print(
        json.dumps(
            {
                "scope": "authored prepared numerical events; no project adaptation, sampling or ledger",
                "python": platform.python_version(),
                "platform": platform.platform(),
                "numba": version("numba"),
                "numpy": version("numpy"),
                "sources": event.source_count,
                "reaches": event.reach_count,
                "samples_per_reach": event.n + 1,
                "first_compiled_event_seconds": warm_seconds,
                "reference": measure(events[: args.reference_events], geometry, compiled=False),
                "compiled": measure(events, geometry, compiled=True),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
