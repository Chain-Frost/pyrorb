"""Shared canonical output constraints for labels and ordinal identifiers."""

from __future__ import annotations

from ..rorb_model import (
    CatchmentModel,
    StormModel,
)


def safe_label(label: str) -> str:
    if any(char in label for char in (",", "\n", "\r", "\x00")):
        message = "Canonical labels cannot contain commas or record delimiters"
        raise ValueError(message)
    if label.strip() != label:
        message = "Canonical labels cannot start or end with whitespace"
        raise ValueError(message)
    return label


def canonical_ids(model: CatchmentModel | StormModel) -> None:
    if isinstance(model, CatchmentModel):
        collections = (
            (tuple(item.identifier for item in model.subareas), "area_"),
            (tuple(item.identifier for item in model.reaches), "reach_"),
            (tuple(item.identifier for item in model.print_locations), "print_"),
        )
    else:
        collections = ((model.subarea_ids, "area_"),)
    for ids, prefix in collections:
        if ids != tuple(f"{prefix}{index + 1}" for index in range(len(ids))):
            message = "Legacy format cannot represent arbitrary object IDs; use stable ordinal IDs"
            raise ValueError(message)
